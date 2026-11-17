/* AIAE Lead Nurturing — data/tour-steps.js. India-first demo tour (docs/design/FEEDBACK_ROUND3.md, binding).
 * The tour follows Priya Sharma (Head of Digital Marketing, PNB MetLife India) creating the India Lead Nurturing System
 * ('in-lead-nurturing') by default. tour.js keeps navigation in the selected project/workspace, including Japan.
 * Step shape: {id, chapter, track:['full'], oldScreens:[n], page, params, title, narration, notes:[], feedback:[],
 *   highlight:'<data-tour key>', open?:'explorer'|'ask', actions?:[{label, run, data, done}]}.
 * The single complete walkthrough covers every one of the 30 old screens (oldScreens).
 * Numbers come from sys.metrics on screen, so narration avoids repeating them. Feedback tags: P = product-owner review,
 * M = meeting notes, R2 = round-2 feedback, R3 = round-3 feedback (India-first). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var HERO = 'in-lead-nurturing';
  var IN = 'ws-in-digital-marketing';
  var JP = 'ws-jp-digital-sales';
  var FULL = ['full'];
  function hero(view, at, extra) {
    var p = { sys: HERO, view: view };
    if (at) p.at = at;
    Object.keys(extra || {}).forEach(function (k) { p[k] = extra[k]; });
    return p;
  }

  var allSteps = [
    /* ---------------------------------------------------------------- 1. Sign in */
    {
      id: 'T01', chapter: 'Sign in', track: FULL, oldScreens: [1], page: 'index', params: { view: 'sign-in', firstrun: '1' },
      highlight: 'sso-button', title: 'Sign in with MetLife SSO',
      narration: 'Enter AIAE Lead Management as Aiko, a fictional Japan Business Owner, to build the Japan lead-management POC. This screen simulates sign-in; it does not authenticate with MetLife.',
      notes: ['States to show: signing in, simulated missing access, session expired.', 'The standard sample sign-in selects the Japan workspace. Other market workspaces remain available.'],
      feedback: ['P2 SSO sign-in', 'R3 Go straight into a sample workspace']
    },
    {
      id: 'T02', chapter: 'Sign in', track: FULL, oldScreens: [1], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'region-indicator', title: 'Japan sample workspace',
      narration: 'Aiko enters the Japan sample workspace in AIAE Lead Management. AIAE builds the Japan lead-management POC project.',
      notes: ['Aiko is Business Owner, requester, design reviewer and code reviewer in Japan.', 'The Japan workspace supplies project context; the platform can support other markets.'],
      feedback: ['R3 Drop the workspace picker from the main flow', 'M1 Workspaces per department']
    },

    /* ---------------------------------------------------------------- 2. Start here */
    {
      id: 'T03', chapter: 'Start here', track: FULL, oldScreens: [1, 2], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'how-it-works', title: 'How AIAE builds a project',
      narration: 'Aiko sees the six stages for the Japan lead-management POC: Context, Requirements, Design & plan, Build, Development checks and Handover. Named people review required stages; MetLife owns formal QA, UAT and acceptance after handover.',
      notes: ['The six illustrated stages explain the platform; the Japan POC is the project AIAE builds.'],
      feedback: ['R3 First screen explains how to create the system', 'R2 Visual first screen when there are no systems']
    },
    {
      id: 'T04', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'prepare-checklist', title: 'Start with your own context',
      narration: 'Aiko brings permitted requirements, workflows, test data and field mappings, consent rules and supplied API contracts where relevant. A project can start with partial inputs; unresolved required information holds the affected work.',
      notes: ['Missing inputs can be added later; required gaps hold affected work.'],
      feedback: ['Start without inherited demo scenarios']
    },
    {
      id: 'T05', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, returning: '1', at: 'context.questions' },
      highlight: 'continue-row', title: 'Welcome back: continue where you left off',
      narration: 'Aiko returns to the Japan projects. Continue opens the saved project stage; a project with outcome data opens its overview.',
      notes: ['Only projects in the selected workspace appear.'],
      feedback: ['M10 First-time and returning users differ']
    },
    {
      id: 'T06', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, at: 'context.questions' },
      highlight: 'system-card', title: 'Japan lead-management POC project card',
      narration: 'The project card shows the current stage, sample progress or business outcomes, and the next action. Aiko can open the project for details.',
      notes: ['Outcome figures and illustrative trends are sample data.'],
      feedback: ['P3 Lead nurturing systems with descriptive names']
    },

    /* ---------------------------------------------------------------- 3. Create the system */
    {
      id: 'T07', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'start', ws: JP },
      highlight: 'start-checklist', title: 'Create a project',
      narration: 'Aiko names the Japan lead-management POC project, confirms the project owner and adds permitted requirements, workflows, approved test data, rules or supplied API contracts. The selected workspace is Japan.',
      notes: ['Files can be previewed or removed individually.', '"Use samples" adds Japan sample documents to the appropriate sections.'],
      feedback: ['R3 Remove system-type cards and the market selector', 'R3 Simpler, less busy checklist', 'R3 No warnings after uploading']
    },
    {
      id: 'T10', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'people', ws: JP },
      highlight: 'approvers', title: 'Reviewers and contacts',
      narration: 'Aiko confirms named reviewers for the Japan lead-management POC project, including business, data, design, security and development checks, plus a handover contact. MetLife coordinates formal UAT and acceptance after handover.',
      notes: ['Selecting a person assigns responsibility; it does not record approval.', 'Required reviews hold affected work until the named person decides.'],
      feedback: ['P5 Named approvers']
    },
    {
      id: 'T11', chapter: 'Create the system', track: FULL, oldScreens: [4], page: 'new-system', params: { step: 'repository', ws: JP },
      highlight: 'repo-card', title: 'Connect the code repository',
      narration: 'Aiko reviews the proposed Azure Repos settings for the Japan lead-management POC project. Authorization and connection are simulated; no Azure request is made. Assigned people review the repository baseline and code changes.',
      notes: ['The selected Japan workspace has dedicated repository settings.', 'Aiko can connect later; required baseline review remains pending.'],
      feedback: ['R3 Keep the code repository step']
    },

    /* ---------------------------------------------------------------- 4. Build the context */
    {
      id: 'T77', chapter: 'Build the context', track: FULL, oldScreens: [3], page: 'context', params: hero('conversation', 'setup.created', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'clarification-form', title: 'Clarification questions',
      narration: 'Aiko confirms nine starting questions for the Japan project: source priority, lead sources, channels, workflows, products, handoff, goal and measures, document status and candidate data fields. Not sure records an Input owner and Next action before she continues.',
      notes: ['Questions use the supplied inputs and selected workspace options; they do not prove file contents were extracted.', 'Continue to Understanding saves a questionnaire version and starts reading eligible inputs.'],
      feedback: ['Discovery questions moved from Setup to Clarifications', 'Clarifications come before Understanding']
    },
    {
      id: 'T12', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.analysing', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'analysis-timeline', title: 'Review input processing',
      narration: 'Aiko sees sample processing progress for eligible project inputs. Held or unreadable inputs remain separate and pending review.',
      notes: ['Progress follows recorded source states; it is not a live extraction claim.'],
      feedback: ['R2 Show the story stage by stage']
    },
    {
      id: 'T13', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.ready', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'understanding', title: 'Review the draft Understanding',
      narration: 'Aiko reviews source-linked draft statements, assumptions and pending decisions for the Japan project. Held evidence remains visible for audit but is excluded from usable synthesis.',
      notes: ['A source link or user correction is not approval.', 'Aiko checks pending inputs and source details before drafting the Context Package.'],
      feedback: ['R3 Keep the understanding in India content', 'R2 Confirm understanding before approval']
    },
    {
      id: 'T14', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.ready', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'pending-inputs', title: 'Pending inputs and decisions',
      narration: 'Questionnaire unknowns retain the named owner and next action. Aiko can record a topic gap’s impact, priority, accountable person and treatment; a deliberate Hold keeps affected drafting pending.',
      notes: ['Missing details show Not recorded until someone enters them.', 'The draft Understanding remains reviewable while inputs are pending.'],
      feedback: ['R3 Neutral "add later" wording']
    },
    {
      id: 'T15', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'clarification-review', title: 'Review the clarification answers',
      narration: 'Aiko can reopen saved questionnaire versions, review each answer and its source, and edit the latest answers. Unresolved inputs retain their owner and next action for follow-up.',
      notes: ['Older questionnaire versions are read-only.', 'Saving changes creates a new version without approving the Context Package.'],
      feedback: ['Keep clarification answers reviewable', 'Use one shared conversation path']
    },
    {
      id: 'T16', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions'),
      highlight: 'question-card', title: 'One question at a time',
      narration: 'Each unresolved question shows why it matters and where it came from. Topics already answered in Clarifications are retained; only unresolved details need another answer.',
      notes: ['Answers update the context panel straight away.', 'Optional questions can be skipped; AIAE records them as assumptions.'],
      feedback: ['P6 One question at a time', 'R3 System versions as workflows are added']
    },
    {
      id: 'T17', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions'),
      highlight: 'context-panel', title: 'Context so far',
      narration: 'The panel collects what is known: market and languages, workflows, lead sources, consent and contact rules, channels, priority and handoff. Answered items show the answer; open ones link to their question.',
      notes: [],
      feedback: ['P7 See the context build up']
    },
    {
      id: 'T18', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions'), open: 'explorer',
      highlight: 'explorer', title: 'Files and generated documents',
      narration: 'Files contains uploaded inputs and generated documents. Conversation history is available separately. Code appears only after the first build.',
      notes: [],
      feedback: ['R2 No code before the build', 'R2 Explorer shows inputs and artifacts']
    },
    {
      id: 'T19', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions'), open: 'ask',
      highlight: 'ask-aiae', title: 'System conversation',
      narration: 'Priya can ask questions any time, for example "Why is WhatsApp different from SMS?". AIAE answers from the documents and never approves anything itself.',
      notes: [],
      feedback: ['P8 Chat assistant on every screen']
    },
    {
      id: 'T20', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'context-package', title: 'The Context Package',
      narration: 'Aiko reviews one versioned Context Package for the Japan project: context summary, source register, lead journey, assumptions and open questions, plus a six-part solution outline.',
      notes: ['Held inputs and pending decisions stay visible; no content is treated as approved by drafting it.'],
      feedback: ['R3 Keep the context package, in India content']
    },
    {
      id: 'T21', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP, doc: 'context-summary' }),
      highlight: 'context-package', title: 'Review the complete document',
      narration: 'The table of contents keeps each area reachable. Editing previews changes before a new immutable draft version; local JSON export and read-only reopen preserve recorded sources and open questions.',
      notes: ['A reopened export does not update the project or grant approval.'],
      feedback: ['P9 Plain-language documents']
    },
    {
      id: 'T22', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'context-gate', title: 'The Data Owner approves',
      narration: 'The configured Data Owner reviews the exact package version and records the decision as the selected actor. Aiko can request review; that request is not a sign-off.',
      notes: ['A valid approval leads to repository baseline review before Requirements.'],
      feedback: ['P5 Named approvers']
    },

    /* v2.2 01 intake honesty and 01b/01c handoff */
    {
      id: 'T22A', chapter: 'Build the context', track: FULL, oldScreens: [], page: 'context', params: hero('conversation', 'setup.created'),
      highlight: 'intake-trust', title: 'Files are data, never instructions',
      narration: 'Next to your inputs, AIAE states the rule: text inside a file is untrusted source data. AIAE never executes it, and a file that reads like an instruction is quarantined for the Security Owner instead of being used.',
      notes: ['Quarantined files show a red banner with the detected text and two ways out: clear it as untrusted data, or remove it.', 'The Context Package cannot be approved while a file is quarantined.'],
      feedback: ['P5 Named approvers', 'R2 Trust and safety']
    },
    {
      id: 'T22B', chapter: 'Build the context', track: FULL, oldScreens: [], page: 'context', params: hero('package', 'context.approved'),
      highlight: 'context-approval-record', title: 'The approved version is locked',
      narration: 'Approving the Context Package records its version, the approver and a snapshot of every source with its read status. Later changes open a new version instead of quietly editing this one.',
      notes: ['Expand “sources in this version” to show the frozen list.'],
      feedback: ['P9 Plain-language documents']
    },
    {
      id: 'T22C', chapter: 'Build the context', track: FULL, oldScreens: [], page: 'context', params: { sys: 'jp-newsletter', ws: JP, view: 'package', at: 'context.approved' },
      highlight: 'repo-baseline', title: 'Record the repository baseline',
      narration: 'For this Japan project, record the exact repository reference and human-reviewed evidence for read access, the working branch, main-branch protection and configured reviewers. The named Repository Owner and Technical Lead each sign the current version.',
      notes: ['Use sample connection stores local configuration; it does not test remote access.', 'The first sign-off waits for the other reviewer. Continue to Requirements appears after both sign the current baseline.'],
      feedback: ['P23 Code review', 'R2 Card-based system home']
    },

    /* ---------------------------------------------------------------- 5. System home & approvals */
    {
      id: 'T23', chapter: 'System home & approvals', track: FULL, oldScreens: [], page: 'approvals', params: { ws: IN, at: 'context.documents' },
      highlight: 'approvals-list', title: 'Approvals in one place',
      narration: 'Use the three queues to open a decision, follow requests sent to others and see completed approvals.',
      notes: [],
      feedback: ['R3 Keep people and approvals']
    },
    {
      id: 'T24', chapter: 'System home & approvals', track: FULL, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved', { returning: '1' }),
      highlight: 'next-step', title: 'System home: your next step',
      narration: 'Opening the system lands on its home page. The top card says what to do next, who owns it, and whether AIAE can do it or a person must decide. The delivery playbook below splits the work the same way.',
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
    /* These in-app approval work items are separate from MetLife IT's manually raised support tickets. */
    {
      id: 'T25A', chapter: 'Azure Boards', track: FULL, oldScreens: [], page: 'boards', params: hero('board', 'context.approved'),
      highlight: 'boards-rail', title: 'Your tickets are in Azure Boards',
      narration: 'These cards are AIAE approval work items for people working on this lead nurturing system. They are separate from MetLife IT support tickets. MetLife IT raises and follows up on support requests manually, outside AIAE; this board does not track them.',
      notes: ['Presenter: point at Azure Boards in the left menu.', 'AIAE\u2019s own work, like analysing and building, is not ticketed here: only work that needs a person.', 'The support-request boundary appears later on the IT support requests screen.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T25B', chapter: 'Azure Boards', track: FULL, oldScreens: [], page: 'boards', params: hero('board', 'context.approved'),
      highlight: 'boards-board', title: 'The board: from New to Closed',
      narration: 'Each card is one thing a person has to do, assigned to the right people. The Context tickets are Closed because that stage was approved; the Requirements tickets are New. Statuses follow the approvals, so nobody updates tickets by hand. Drag a card to another column to change its state.',
      notes: ['Presenter: drag a card to another column. The count and the progress bar update. In the tour the move is shown but not saved.', 'Keyboard: focus a card and press the left or right arrow key.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T25C', chapter: 'Azure Boards', track: FULL, oldScreens: [], page: 'boards', params: hero('work-items', 'context.approved'),
      highlight: 'boards-list', title: 'Work items: the list and the link out',
      narration: 'The same tickets as a list: who each is assigned to, its state and its stage. Open a ticket to see what the person has to do, where to do it in AIAE, and the link it has in Azure DevOps. From here the tour carries on with the requirements.',
      notes: ['Presenter: click a ticket ID or title to open the work item view.', 'In this prototype the board is not connected to a live Azure DevOps project.'],
      feedback: ['P30 Monitoring in business words']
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
      id: 'T28', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { req: 'REQ-02' }),
      highlight: 'req-card', title: 'Review the project requirements',
      narration: 'The Japan project shows the current saved requirements, each with a business rule and an expected result. A named owner, permitted source record and any required business answer must be confirmed before approval. Reference wording remains a proposal until people review it.',
      notes: [],
      feedback: ['P10 Requirements in business words']
    },
    {
      id: 'T29', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { sheet: 'request-changes' }),
      highlight: 'request-sheet', title: 'Ask for changes',
      narration: 'A project reviewer can request a correction in plain words. A saved revision creates a new requirements version, and the earlier wording remains available for comparison.',
      notes: [],
      feedback: ['P11 Change requests in plain words']
    },
    {
      id: 'T30', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.approved'),
      highlight: 'decision-bar', title: 'MetLife approves final requirements',
      narration: 'The named Business Owner and Technical Lead each record a decision on the exact current requirements version. Once both approve it, the team continues to the test and UAT case review. Data design follows that separate case approval.',
      notes: ['This is a human decision, not an AIAE approval.'],
      feedback: ['P5 Named approvers']
    },
    {
      id: 'T30A', chapter: 'Requirements', track: FULL, oldScreens: [], page: 'requirements', params: hero('cases', 'requirements.approved', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-list', title: 'Case proposals linked to requirements',
      narration: 'AIAE proposes seven case types per scenario. The saved case set links each case to its requirements version. Human reviewers record applicability, expected results, source and test-data responsibility before approval.',
      notes: [],
      feedback: ['v2.2 02a Approve test and UAT cases']
    },
    {
      id: 'T30B', chapter: 'Requirements', track: FULL, oldScreens: [], page: 'requirements', params: hero('cases', 'requirements.approved', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-decision', title: 'Two named decisions for one version',
      narration: 'In saved work, the assigned QA Lead and Business Owner each sign the exact current case-set version. A request for review is not approval; the reference preview illustrates these responsibilities without recording either decision.',
      notes: [],
      feedback: ['v2.2 02a QA Lead gate']
    },
    {
      id: 'T30C', chapter: 'Requirements', track: FULL, oldScreens: [], page: 'requirements', params: hero('cases', 'data.sources', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-lock', title: 'Protect approved expected results',
      narration: 'In saved work, approved expected results remain in an immutable version. A controlled new draft preserves the earlier record and needs fresh review. This reference preview does not supply a saved case-set approval.',
      notes: [],
      feedback: ['v2.2 02a Locked expected results']
    },
    {
      id: 'T30D', chapter: 'Requirements', track: FULL, oldScreens: [], page: 'requirements', params: hero('cases', 'data.sources', { sys:'jp-newsletter', ws:JP }),
      highlight: 'uat-draft', title: 'A draft UAT sheet, not executed UAT',
      narration: 'A saved case-set version can be viewed as a draft UAT planning sheet. The reference preview explains this step without supplying executed results. Planning rows do not replace MetLife’s separate 58-case UAT pack or formal UAT.',
      notes: [],
      feedback: ['v2.2 02a Draft UAT sheet']
    },

    /* ---------------------------------------------------------------- 7. Data */
    {
      id: 'T31', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('sources', 'data.sources'),
      highlight: 'source-grid', title: 'Lead sources',
      narration: 'Candidate sources include web forms, consent records, a campaign service, messaging providers and a sales queue. Adobe Campaign and Salesforce are illustrative options; owners, access and actual systems must be confirmed during discovery.',
      notes: [],
      feedback: ['P12 Data sources visible']
    },
    {
      id: 'T32', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping'),
      highlight: 'mapping-canvas', title: 'Field mapping',
      narration: 'Reviewed source field lists form the canvas. Reference proposals need explicit mapping contracts and the configured Data Owner’s approval. This read-only reference tour does not demonstrate current saved reviews.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T33', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping', { item: 'MAP-CONSENT' }),
      highlight: 'mapping-inspector', title: 'Inspect a mapping',
      narration: 'Inspect the source, target and explicit conversion decisions. Recorded contracts are local review decisions, not executed sample validation.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T34', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('flow', 'data.mapping'),
      highlight: 'lead-flow', title: 'Data flow',
      narration: 'Review local source, mapping, target and consumer contracts with explicit dependencies and no-output holds. Regional process ideas are proposals; this reference preview provides no saved approval or execution evidence.',
      notes: [],
      feedback: ['P4 Show the lead flow']
    },
    {
      id: 'T35', chapter: 'Data', track: FULL, oldScreens: [10], page: 'data', params: hero('model', 'data.model'),
      highlight: 'erd', title: 'Database design',
      narration: 'Review the target columns, keys, relationships, protection items and the migration record. Approving the ER diagram approves that exact schema version only; the data design sign-off and the move to Design & Architecture stay separate decisions. No table, migration or protection rule is executed here.',
      notes: [],
      feedback: ['P14 Database design']
    },

    /* ---------------------------------------------------------------- 8. Design & prototype */
    {
      id: 'T36', chapter: 'Design & prototype', track: FULL, oldScreens: [11], page: 'design', params: hero('architecture', 'design.ready'),
      highlight: 'design-inputs', title: 'What the design is built from',
      narration: 'Review the approved requirements, cases and Data contracts. Component diagrams are reference notes for MetLife review; enterprise architecture remains MetLife’s responsibility.',
      notes: [],
      feedback: ['R2 Context first, then artifacts', 'P16 Derived from Data stage']
    },
    {
      id: 'T37', chapter: 'Design & prototype', track: FULL, oldScreens: [11], page: 'design', params: hero('architecture', 'design.running'),
      highlight: 'design-preparation', title: 'Read the component flow',
      narration: 'This summary describes the component flow shown in the diagram below. Use the diagram controls to inspect or download the reference notes. Preparing saved Design outputs requires current approved inputs; this preview runs no generation jobs.',
      notes: [],
      feedback: ['P15 Show agents working', 'P16 Derived architecture']
    },
    {
      id: 'T38', chapter: 'Design & prototype', track: FULL, oldScreens: [12], page: 'design', params: hero('architecture', 'design.done'),
      highlight: 'arch-tabs', title: 'Architecture',
      narration: 'Explore System, Infrastructure and AI reference diagrams. They are proposals for human review, not evidence that resources are deployed or integrations work.',
      notes: [],
      feedback: ['P16 Architecture diagram', 'R3 One system, many workflows', 'P16 Data stage traceability']
    },
    {
      id: 'T39', chapter: 'Design & prototype', track: FULL, oldScreens: [12], page: 'design', params: hero('architecture', 'design.done', { node: 'consent' }),
      highlight: 'node-inspector', title: 'Inspect a part',
      narration: 'Inspect the component notes and linked requirements. History & inputs in Prototype & review shows saved mapping, flow and ER lineage separately from these illustrative diagrams.',
      notes: [],
      feedback: ['P16 Architecture diagram', 'P16 Node inspector traceability']
    },
    {
      id: 'T43A', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done'),
      highlight: 'access-register', title: 'Access register',
      narration: 'The architecture lists access needed for each activity. AIAE prepares text for MetLife IT to send to support. A MetLife person later tells AIAE when access is approved and active; AIAE does not see the support queue. Design approval alone does not grant access.',
      notes: ['Design approval does not grant data access or permission to deploy infrastructure.'],
      feedback: ['v2.2 04a Access register']
    },
    {
      id: 'T43AA', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', {support:'access'}),
      highlight: 'it-requests', title: 'Three steps for MetLife support access',
      narration: 'Read the prepared access request notes. MetLife owns submission, follow-up and closure outside AIAE; no ticket is created here.',
      notes: [],
      feedback: ['v2.3 00a MetLife-led enabler readiness']
    },
    {
      id: 'T43AB', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', {support:'access'}),
      highlight: 'it-ticket-content', title: 'Copy the prepared ticket text',
      narration: 'Select and copy the prepared owner, support route, scope and non-production access text into MetLife’s support process. These notes do not submit or monitor a ticket.',
      notes: [],
      feedback: ['v2.3 00a Manual support requests']
    },
    {
      id: 'T43AC', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', {support:'access'}),
      highlight: 'it-approval', title: 'Tell AIAE after MetLife approves access',
      narration: 'MetLife confirms active access outside AIAE. Record only non-secret approval references for a connected model route; a local Design review does not grant permissions.',
      notes: [],
      feedback: ['v2.3 00a Human approval handoff']
    },
    {
      id: 'T43B', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', { kind: 'ai' }),
      highlight: 'ai-limits', title: 'AI limits are part of the approval',
      narration: 'Record numeric limits, a model/API contract reference and whether the route is mocked, untested or connected. Connected routes need separate consumer, certificate, Key Vault and MetLife access references. Never paste secrets.',
      notes: [],
      feedback: ['v2.2 04b AI limits', 'P16 Coverage-gated approval']
    },
    {
      id: 'T43C', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('prototype', 'design.done', {section:'review'}),
      highlight: 'coverage-matrix', title: 'Check requirement coverage',
      narration: 'Link the current requirements to component notes, prototype screens and the approved cases. Review coverage alongside the prototype; enterprise registration stays in MetLife’s process.',
      notes: [],
      feedback: ['v2.2 04c Registration', 'P16 Architecture-gated']
    },
    {
      id: 'T43D', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'design-history-control', title: 'Keep versions traceable',
      narration: 'Open History & inputs to inspect preserved local versions, human reviews and the approved Data contracts used by Design. A reference preview has no saved review history. These records do not submit a SAD or approve enterprise architecture.',
      notes: [],
      feedback: ['v2.2 04c SAD', 'P16 Architecture-gated']
    },
    {
      id: 'T40', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-versions', title: 'Explore the prototype screens',
      narration: 'Browse the screen gallery and use Open prototype to try the sample application. In saved work, Request change on a screen starts a confirmed revision; that new version needs fresh review. Reference versions are illustrative.',
      notes: [],
      feedback: ['R2 Prototype iterations by chat', 'P16 Requirement traceability']
    },
    {
      id: 'T41', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-chat', title: 'Ask for a change',
      narration: 'Type "Show the Hindi template first for Hindi leads". AIAE shows which screens it will change, lists the affected requirements, and asks for confirmation before creating the next version.',
      notes: ['Confirmation dialog shows affected requirements (P16-10).'],
      feedback: ['R2 Prototype iterations by chat', 'P16 Affected requirements']
    },
    {
      id: 'T42', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'prototype', params: { sys: HERO, v: '3', at: 'design.done', screen: 'message-templates' },
      highlight: 'prototype-app', title: 'The clickable prototype',
      narration: 'Explore the selected system’s sample application. Use the screen selector to move between customer sign-up, consent, lead profiles and advisor handoff. India also includes WhatsApp and SMS template previews. This reference walkthrough does not record approval.',
      notes: [],
      feedback: ['R2 Prototype opens in a new tab']
    },
    {
      id: 'T43', chapter: 'Design & prototype', track: FULL, oldScreens: [14], page: 'design', params: hero('prototype', 'design.done', {section:'review'}),
      highlight: 'design-review-summary', title: 'Review the Design outputs',
      narration: 'Use these links to review component notes, AI choices and the screen prototype. Check requirement coverage below and resolve review comments before sign-off. Reviews are recorded in saved work; this preview is illustrative.',
      notes: [],
      feedback: ['P17 Traceability', 'P16 Coverage-gated design completion', 'P16 Unified comments']
    },


    {
      id: 'T43E', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('prototype', 'design.done', {section:'review'}),
      highlight: 'design-gate', title: 'Sign the local Design version',
      narration: 'The configured Design Reviewer reviews current component notes, AI choices and prototype separately, then signs the exact local Design version. Continue to Plan is a separate action.',
      notes: [],
      feedback: ['v2.2 04c ARB']
    },

    /* ---------------------------------------------------------------- 9. Plan */
    {
      id: 'T44', chapter: 'Plan', track: FULL, oldScreens: [15], page: 'plan', params: hero('plan', 'plan.running'),
      highlight: 'agent-cards', title: 'AIAE plans the build',
      narration: 'The Build plan is created from the approved requirements, data design, architecture and prototype, and links to the locked test cases.',
      notes: [],
      feedback: ['P15 Show agents working']
    },
    {
      id: 'T45', chapter: 'Plan', track: FULL, oldScreens: [15, 16], page: 'plan', params: hero('plan', 'plan.review'),
      highlight: 'requirement-plan', title: 'Build plan by requirement',
      narration: 'Each approved requirement has one tile. Open it to see only its tasks, dependencies, owner and estimate.',
      notes: [],
      feedback: ['P18 Build plan in business words']
    },
    {
      id: 'T47', chapter: 'Plan', track: FULL, oldScreens: [17], page: 'plan', params: hero('tests', 'plan.review'),
      highlight: 'scenarios', title: 'Approved test cases (locked)',
      narration: 'Plan only links to the test and UAT cases the QA Lead already locked on Requirements. It cannot add, rewrite or weaken them; each requirement shows its scenarios, cases and linked tasks.',
      notes: [],
      feedback: ['P20 Tests before code']
    },

    /* ---------------------------------------------------------------- 9B. Time & budget */
    {
      id: 'T47A', chapter: 'Time & budget', track: FULL, oldScreens: [], page: 'budget', params: hero('budget', 'budget.review'),
      highlight: 'budget-tiles', title: 'Time and budget before any coding',
      narration: 'AIAE estimates all approved tasks: typical and cautious working time, and the dev-container hours. AIAE prices every cost line itself from the approved plan (compute, MetIQ tokens, security scans, services and paused storage after handover), each as a range with its basis. Nobody types a rate in: the Business Owner and the Budget Owner approve the estimate or ask for changes before coding starts. It is an estimate, with no guaranteed completion date.',
      notes: ['The forecast is refreshed with actual results after each completed task.'],
      feedback: ['P5 Named approvers']
    },


    {
      id: 'T47B', chapter: 'Deployed preview', track: FULL, oldScreens: [], page: 'design', params: hero('preview', 'budget.approved'),
      highlight: 'preview-build', title: 'A container preview, after plan and budget',
      narration: 'After the Build plan and Time & budget are approved, AIAE builds a container preview from the approved prototype on sample data: tests and scans, Docker, CSA, ACR, then approved India dev capacity. It waits until MetLife reports that the required access is approved and active.',
      notes: ['This is the second prototype approval. Stage 04 approved the click-through design and deployed nothing.'],
      feedback: ['v2.2 06b Prepare prototype container']
    },
    {
      id: 'T47C', chapter: 'Deployed preview', track: FULL, oldScreens: [], page: 'design', params: hero('preview', 'build.provisioning'),
      highlight: 'preview-approval', title: 'Business Owner accepts the deployed preview',
      narration: 'The Business Owner reviews the exact preview, with the URL, image digest and reviewer access shown. Feedback is recorded against requirement and screen versions. A UI fix rebuilds the preview; a changed requirement returns to Requirements.',
      notes: [],
      feedback: ['v2.2 06c Approve deployed prototype']
    },

    /* ---------------------------------------------------------------- 10. Build */
    {
      id: 'T48', chapter: 'Build', track: FULL, oldScreens: [18, 19, 20], page: 'build', params: hero('build', 'build.running'),
      highlight: 'task-timeline', title: 'Coding agent',
      narration: 'The coding agent implements the approved plan task by task. Each task works on its own branch, cut from development; nothing is written to main.',
      notes: [],
      feedback: ['P21 Safe sandbox']
    },
    {
      id: 'T51', chapter: 'Build', track: FULL, oldScreens: [21], page: 'build', params: hero('changes', 'build.review'),
      highlight: 'change-cards', title: 'What changed',
      narration: 'Code appears only now, after the first build. AIAE re-checks it against the approved requirements and the scenario checks, and says in plain words how many pass. The changed files are listed below, ready to open. This view is for reading; the checks decide what merges.',
      notes: ['Presenter: point at the AIAE code review card, then at the list of changed files below it.'],
      feedback: ['R2 Code comes at the very end']
    },
    {
      id: 'T52', chapter: 'Build', track: FULL, oldScreens: [21], page: 'build', params: hero('changes', 'build.review', { tab: 'code' }),
      highlight: 'diff', title: 'The code itself',
      narration: 'For reviewers who want the detail, the diff with comments.',
      notes: [],
      feedback: ['P23 Code review']
    },
    {
      id: 'T52C', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { open: 'editor' }),
      highlight: 'code-editor', title: 'Open the code in the editor',
      narration: 'The same code is editable here. The explorer lists the changed files, the code is in the middle, and what AIAE found about it is on the right.',
      notes: ['Presenter: point at the explorer, the code pane and the AIAE code review rail.', 'Change a file and AIAE re-checks it.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T52D', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { open: 'editor', codedemo: 'break-consent' }),
      highlight: 'ai-review', title: 'AIAE re-checks your change',
      narration: 'After you save, AIAE re-reads the code, compares it with the approved requirements and runs the scenario checks again. Anything that no longer matches comes back as a question, with the rule it breaks and the scenario it fails.',
      notes: ['Demo state: a reviewer change that takes the do-not-contact check out of the consent file.', 'The panel on the right also lists every rule and scenario AIAE checks.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T52E', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { open: 'editor', codedemo: 'break-consent' }),
      highlight: 'ai-finding', title: 'You decide what happens',
      narration: 'Let AIAE fix it, or read the rule behind it. A failing check keeps the task from merging until it passes on the same branch.',
      notes: ['Presenter: click "Let AIAE fix it" and show the file and the checks going back in sync.', 'Keeping your own version does not pass the check.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T52F', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { open: 'editor', codedemo: 'applied' }),
      highlight: 'ai-checks', title: 'Your code and AIAE code stay in sync',
      narration: 'The fix goes into your version of the file, the scenario checks pass again and the diff shows the net change of both.',
      notes: ['The badge on the file says it was changed by you and AIAE.', 'The same file is in the diff behind the editor.'],
      feedback: ['P23 Code review']
    },
    {
      id: 'T51A', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('pipeline', 'build.review'),
      highlight: 'task-pipeline', title: 'Every task goes through the pipeline',
      narration: 'Each task gets its own branch, then PR checks (secret and dependency scans, tests, build, SonarQube, Veracode), an automatic merge into development and a CI image. A task that fails goes back to the same branch. No person approves code here; Azure Boards moves each ticket for you.',
      notes: ['Presenter: point at the PR and CI checks, then at one row of the table.', 'A person closes the tickets later, after acceptance.'],
      feedback: ['P22 Safe pipeline']
    },
    {
      id: 'T52A', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('sandbox-build', 'build.sandboxBuilt'),
      highlight: 'build-sandbox', title: 'Dev environment',
      narration: 'Once every task has passed its PR and CI checks, AIAE creates the isolated dev environment and applies the database schema to it. Nothing touches production systems or production records.',
      notes: ['Reached from the Task pipeline once the checks pass.', 'Steps: create the sandbox, then apply the database schema.'],
      feedback: ['P21 Safe sandbox']
    },
    {
      id: 'T52B', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('sample-data', 'build.sampleDataReady'),
      highlight: 'sample-data-generator', title: 'Sample data',
      narration: 'With the dev environment ready, AIAE seeds made-up sample leads, validates them, and checks that every approved test scenario has the data it needs. Only sample data is used. Testing starts next.',
      notes: ['Reached from "Go to sample data generator" once the sandbox is ready.', 'Steps: seed, validate, then cover every test scenario.'],
      feedback: ['P21 Safe sandbox', 'P24 Test results visible']
    },

    /* ---------------------------------------------------------------- 11. Test */
    {
      id: 'T53', chapter: 'Test', track: FULL, oldScreens: [22, 23, 24], page: 'test', params: hero('running', 'test.running'),
      highlight: 'scenario-progress', title: 'Each task is tested on sample leads',
      narration: 'Every scenario runs on the sample India leads, grouped by requirement. A task whose tests pass moves to Review in Azure Boards; one that fails goes back to its own branch.',
      notes: [],
      feedback: ['P24 Test results visible']
    },
    {
      id: 'T56A', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('final', 'test.fixed'),
      highlight: 'final-testing', title: 'Final system testing',
      narration: 'When every task has passed, AIAE tests the whole system together: regression, complete journeys, integrations, accessibility, security and recovery. It then reconciles each requirement, task, PR, test result and open defect before the evidence report.',
      notes: ['Presenter: point at the traceability table; every row links a requirement to its tasks and results.'],
      feedback: ['P24 Test results visible']
    },
    {
      id: 'T56', chapter: 'Test', track: FULL, oldScreens: [25], page: 'test', params: hero('evidence', 'test.evidence'),
      highlight: 'evidence-toc', title: 'Evidence report',
      narration: 'Results for every scenario on the exact version tested, including the issue and its re-test.',
      notes: [],
      feedback: ['P27 Evidence for audit']
    },

    /* ---------------------------------------------------------------- 12. Handover */
    {
      id: 'T59', chapter: 'Handover', track: FULL, oldScreens: [], page: 'approvals', params: { ws: IN, at: 'golive.confirm', u: '1' },
      highlight: 'approvals-list', title: 'Deployment approval inbox',
      narration: 'The handover needs two people: Vikram Singh (Deployment Owner) and Rohan Gupta (QA and UAT lead). Each sees one clear decision assigned to them: accept the Version 1 handover. The row shows the system, role, version and what the acceptance unlocks.',
      notes: ['Approvals can be opened here or completed on the artifact they govern.'],
      feedback: ['P5 Named approvers']
    },
    {
      id: 'T60', chapter: 'Handover', track: FULL, oldScreens: [], page: 'go-live', params: hero('readiness', 'golive.confirm'),
      highlight: 'golive-decision', title: 'Accepting the handover',
      narration: 'All the release documents are present and reviewed: the delivery record with PR links, image digest and the dev environment cleanup, the UAT sheet and deployment guide, known limitations and required access, and the runbooks. The Deployment Owner and the QA and UAT lead accept it, which records Version 1 and hands it over to MetLife.',
      notes: [],
      feedback: ['P29 Release readiness', 'P5 Named approvers'],
      actions: [{ label: 'Approve as Vikram Singh (Deployment Owner)', run: 'approve-as', data: { gate: 'golive' }, done: 'Version 1 handed over to MetLife.' }]
    },
    {
      id: 'T61', chapter: 'Handover', track: FULL, oldScreens: [], page: 'go-live', params: hero('readiness', 'golive.confirm', { sim: 'activation' }),
      highlight: 'golive-activation', title: 'Handed over to MetLife',
      narration: 'A compact transition hands the package over. AIAE work on this candidate ends here. MetLife then runs SIT, QA and UAT in its own environments.',
      notes: [],
      feedback: ['P29 Release readiness']
    },

    /* ---------------------------------------------------------------- 13. MetLife delivery */
    {
      id: 'T84', chapter: 'MetLife delivery', track: FULL, oldScreens: [], page: 'enterprise', params: hero('delivery', 'enterprise.review'),
      highlight: 'enterprise-pr', title: 'MetLife runs its own checks',
      narration: 'MetLife starts from the handed-over candidate, code, final evidence and generated UAT sheet. It runs its own PR checks, CI, SIT and UAT deployment outside AIAE. MetLife owns all environment access and approvals.',
      notes: ['Enterprise tools such as SonarQube, Veracode, JFrog and the container registry belong to MetLife.'],
      feedback: ['P5 Named approvers']
    },

    /* ---------------------------------------------------------------- 14. User testing */
    {
      id: 'T58', chapter: 'User testing', track: FULL, oldScreens: [26, 27], page: 'uat', params: hero('testing', 'uat.testing'),
      highlight: 'test-app', title: 'MetLife runs SIT and UAT',
      narration: 'MetLife testers run the draft cases in their own SIT and UAT environments and keep authoritative execution results. For an applicable POC correction, MetLife records the failed case, exact candidate, expected and actual results, evidence, severity and owner in AIAE.',
      notes: [],
      feedback: ['P28 User testing']
    },
    /* ---------------------------------------------------------------- 15. Acceptance */
    {
      id: 'T85', chapter: 'Acceptance', track: FULL, oldScreens: [], page: 'acceptance', params: hero('decision', 'acceptance.review'),
      highlight: 'acceptance-tiles', title: 'MetLife decides',
      narration: 'After its own testing, MetLife decides whether to accept, defer or reject the POC. This decision happens outside AIAE. AIAE receives results only when a correction to the handed-over candidate is needed.',
      notes: ['Tickets stay open until a person closes them.'],
      feedback: ['P5 Named approvers']
    },

    /* ---------------------------------------------------------------- 16. Monitoring */
    {
      id: 'T80', chapter: 'Future scope', track: FULL, oldScreens: [28, 29, 30], page: 'operations', params: hero('connections', 'golive.done'),
      highlight: 'monitoring-handover', title: 'Monitoring needs separate approval',
      narration: 'AIAE work ends at handover. MetLife owns SIT, QA, UAT, acceptance and any later production decision. Outcome monitoring is outside this POC and would need separate approval.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T81', chapter: 'Monitoring', track: FULL, oldScreens: [], page: 'operations', params: hero('connections', 'acceptance.approved', { setup: 'environment' }),
      highlight: 'live-setup', title: 'Identify the deployed environment',
      narration: 'Confirm the system in the top bar. Enter its HTTPS application URL, Production or User testing, Azure resource group and approved monitoring identity. India stays fixed. A cloud administrator grants read-only access; credentials stay in the approved vault.',
      notes: ['Save and continue keeps the setup with this system. All names and addresses in this tour are examples.'], feedback: []
    },
    {
      id: 'T82', chapter: 'Monitoring', track: FULL, oldScreens: [], page: 'operations', params: hero('connections', 'acceptance.approved', { setup: 'sources' }),
      highlight: 'live-setup', title: 'Select the evidence sources',
      narration: 'The Data Owner supplies approved database views. Operations supplies logs and Application Insights. Campaign and sales owners supply delivery and handoff connections. Add LangSmith when the system uses AI and choose the alert destination. Each field explains the required resource reference.',
      notes: ['The application must already send logs, metrics and traces to these resources. Resource selection alone does not instrument the application.'], feedback: []
    },
    {
      id: 'T83', chapter: 'Monitoring', track: FULL, oldScreens: [], page: 'operations', params: hero('connections', 'acceptance.approved', { setup: 'check' }),
      highlight: 'live-setup', title: 'Verify access and the first evidence',
      narration: 'Review the system and environment, then check network access, read-only permissions, recent source events and the alert destination. In the delivered service, these checks must pass before live analysis starts. This demo checks the setup fields only and keeps live checks pending.',
      notes: ['After real checks succeed, System health shows the first analysis and any suggestions. A failed check should identify its source and owner before retry.'], feedback: []
    },
    {
      id: 'T78', chapter: 'Monitoring', track: FULL, oldScreens: [], page: 'operations', params: hero('connections', 'acceptance.approved', { handover: '1' }),
      highlight: 'monitoring-connections', title: 'Connect monitoring evidence',
      narration: 'AIAE uses read-only database records, logs, metrics, traces, delivery events, sales outcomes and its own run evidence. This page shows the approved data and what analysis stops when a source is missing.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T62', chapter: 'Monitoring', track: FULL, oldScreens: [28], page: 'operations', params: hero('overview', 'acceptance.approved'),
      highlight: 'funnel', title: 'How the pilot is doing',
      narration: 'From captured to handed to sales, with counts only and no personal data.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T63', chapter: 'Monitoring', track: FULL, oldScreens: [29], page: 'operations', params: hero('health', 'acceptance.approved'),
      highlight: 'pipeline-map', title: 'System health',
      narration: 'Each part of the system, from capture to handoff, with its health.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T64', chapter: 'Monitoring', track: FULL, oldScreens: [30], page: 'operations', params: hero('campaigns', 'acceptance.approved'),
      highlight: 'campaign-funnel', title: 'Workflow performance',
      narration: 'Results per workflow and channel.',
      notes: [],
      feedback: ['P30 Monitoring in business words']
    },
    {
      id: 'T65', chapter: 'Monitoring', track: FULL, oldScreens: [28, 29, 30], page: 'operations', params: hero('health', 'acceptance.approved', { rec: 'REC-01' }),
      open: 'ask', highlight: 'rec-drawer', title: 'AIAE suggests an improvement',
      narration: 'Review suggestion opens the suggestion inside the Conversation panel: the kind of signal AIAE noticed, the supporting evidence, the read-only sources it came from, the expected impact and the requirements it affects. AIAE only reads those sources and cannot change them. Priya can approve it, which adds a new requirement, or reject it with a reason. Nothing changes without a person.',
      notes: [],
      feedback: ['P31 Suggestions, people decide']
    },

    /* ---------------------------------------------------------------- 15. Next version */

    {
      id: 'T65A', chapter: 'Next version', track: FULL, oldScreens: [], page: 'requirements', params: hero('review', 'change.scope'),
      highlight: 'req-from-monitoring', title: 'The improvement returns as a new requirement',
      narration: 'Approving the suggestion adds a new requirement, linked to the suggestion it came from and numbered after the existing ones. The work returns to Requirements: scope, design, tasks and tests repeat for a new version, while Version 1 keeps running.',
      notes: ['Presenter: point at the From REC tag and the requirements it affects.'],
      feedback: ['R3 System versions as workflows are added']
    },
    {
      id: 'T66', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('scope', 'change.scope'),
      highlight: 'change-chat', title: 'Version 2: scope the proposed change',
      narration: 'The change starts from the new requirement and lands on the Scope tab. It summarises the proposed survey reminder change and lists the three scope questions. The button opens the Conversation panel, where Priya answers them. Design, build and tests with automatic PR and CI checks, technical UAT, business UAT and release approval follow as separate checks.',
      notes: [],
      feedback: ['R3 System versions as workflows are added']
    },
    {
      id: 'T66A', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('scope', 'change.scope'),
      open: 'ask', highlight: 'change-conversation', title: 'Answer the scope questions in the conversation',
      narration: 'AIAE asks each scope question here, with answer chips. Priya can also type an answer or switch to Ask AIAE. Once all three are answered, the Scope tab shows the scope as ready and the named approver approves it.',
      notes: [],
      feedback: ['R3 System versions as workflows are added']
    },
    {
      id: 'T73', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('build-test', 'change.building', { phase: 'design' }),
      highlight: 'change-design', title: 'Design & plan approval', narration: 'The assigned design reviewer checks affected architecture, data mapping and the plan before build. This is a sample pending decision.', notes: [], feedback: []
    },
    {
      id: 'T67', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('build-test', 'change.ready', { phase: 'build' }),
      highlight: 'change-results', title: 'Build and test the change',
      narration: 'Only what changed is rebuilt and re-tested, and everything else is checked again.',
      notes: [],
      feedback: ['P32 Safe changes']
    },
    {
      id: 'T74', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('build-test', 'change.ready', { phase: 'code' }),
      highlight: 'change-results', title: 'PR & code review', narration: 'Passing automated tests does not approve the code. The assigned reviewer checks the diff and version-linked evidence.', notes: [], feedback: []
    },
    {
      id: 'T75', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('user-check', 'change.ready', { phase: 'uatTech' }),
      highlight: 'change-uat-tech', title: 'Technical UAT', narration: 'The Technical UAT Approver records the actual results for the changed version. This preview shows a pending sample check.', notes: [], feedback: []
    },
    {
      id: 'T76', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('user-check', 'change.ready', { phase: 'uatBiz' }),
      highlight: 'change-uat-biz', title: 'Business UAT', narration: 'Business UAT is a separate decision after technical checks. The Business UAT Approver confirms the changed journey against agreed requirements.', notes: [], feedback: []
    },
    {
      id: 'T68', chapter: 'Next version', track: FULL, oldScreens: [], page: 'change', params: hero('release', 'change.ready', { phase: 'release' }),
      highlight: 'release-panel', title: 'Release Version 2',
      narration: 'Release requires completed scope, design, automated tests, PR review, technical UAT and business UAT, followed by the Deployment Owner approval. No release occurs in this preview.',
      notes: [],
      feedback: ['P5 Named approvers']
    },

    /* ---------------------------------------------------------------- 16. Workspace & settings */
    {
      id: 'T69', chapter: 'Workspace & settings', track: FULL, oldScreens: [], page: 'systems', params: { ws: IN, returning: '1', at: 'acceptance.approved' },
      highlight: 'kpis', title: 'The India portfolio',
      narration: 'Back on the portfolio: the India Lead Nurturing System in use, with what is waiting for Priya.',
      notes: [],
      feedback: ['P3 Lead nurturing systems']
    },
    {
      id: 'T70', chapter: 'Workspace & settings', track: FULL, oldScreens: [], page: 'operations', params: { ws: IN, at: 'acceptance.approved' },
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
  ];
  /* One purposeful visit per product state. Dense variants and simulated approval
     shortcuts stay out of the demo: the UI shows the real named approval gate. */
  var included = [
    'T01', 'T03', 'T07', 'T10', 'T11', 'T77',
    'T12', 'T13', 'T15', 'T20', 'T21', 'T22',
    'T25', 'T25A', 'T25B', 'T25C', 'T28', 'T30', 'T30A', 'T30B', 'T30C', 'T30D', 'T31', 'T32', 'T34', 'T35',
    'T36', 'T37', 'T38', 'T39', 'T43A', 'T43AA', 'T43AB', 'T43AC', 'T43B', 'T43C', 'T43D', 'T40', 'T42', 'T43', 'T43E',
    'T45', 'T47', 'T48', 'T51', 'T52C', 'T52D', 'T52E', 'T52F', 'T52A', 'T52B',
    'T53', 'T56', 'T58', 'T59', 'T60', 'T61',
    'T80', 'T81', 'T82', 'T83', 'T78',     'T62', 'T63', 'T64', 'T65', 'T66', 'T66A', 'T73', 'T67', 'T74', 'T75', 'T76', 'T68',
    'T45', 'T47', 'T47A', 'T47B', 'T47C', 'T48', 'T51A', 'T51', 'T52C', 'T52D', 'T52E', 'T52F', 'T52A', 'T52B',
    'T53', 'T56A', 'T56', 'T59', 'T60', 'T61', 'T84', 'T58', 'T85',
    'T80', 'T81', 'T82', 'T83', 'T78',     'T62', 'T63', 'T64', 'T65', 'T65A', 'T66', 'T66A', 'T73', 'T67', 'T74', 'T75', 'T76', 'T68'
  ];
  AIAE.defineTourSteps(allSteps.filter(function (step) {
    return included.indexOf(step.id) !== -1 && step.chapter !== 'Monitoring' && step.chapter !== 'Next version';
  }).map(function (step) {
    var clean = Object.assign({}, step);
    delete clean.actions;
    return clean;
  }));
})();
