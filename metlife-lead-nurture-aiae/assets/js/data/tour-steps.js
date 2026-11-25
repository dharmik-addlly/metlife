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
      id: 'T00I', chapter: 'Sign in', track: FULL, oldScreens: [], page: 'index', params: { view: 'sign-in', firstrun: '1' }, intro: true,
      highlight: 'index-page-intro', title: 'Welcome: understand the workspace',
      narration: 'AIAE helps teams turn business context into a reviewed lead-management application. This walkthrough follows the proposed work from setup to testing and handover, using sample data and human review checkpoints.', notes: [], feedback: []
    },
    {
      id: 'T01', chapter: 'Sign in', track: FULL, oldScreens: [1], page: 'index', params: { view: 'sign-in', firstrun: '1' },
      highlight: 'sign-in-form', title: 'Sign in with your email and password',
      narration: 'The demo email address and password are already filled in. Select Sign in to open your workspace. Use Switch demo account if you want to explore with another sample user.',
      notes: ['States to show: signing in, simulated missing access, session expired.', 'The standard sample sign-in selects the {market} workspace. Other market workspaces remain available.'],
      feedback: ['Email and password sign-in', 'R3 Go straight into a sample workspace']
    },
    {
      id: 'T02', chapter: 'Sign in', track: FULL, oldScreens: [1], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'region-indicator', title: '{market} sample workspace',
      narration: '{persona} enters the {market} sample workspace in AIAE Lead Management. AIAE builds the {market} lead-management POC project.',
      notes: ['{persona} is Business Owner, requester, design reviewer and code reviewer in {market}.', 'The {market} workspace supplies project context; the platform can support other markets.'],
      feedback: ['R3 Drop the workspace picker from the main flow', 'M1 Workspaces per department']
    },

    /* ---------------------------------------------------------------- 2. Start here */
    {
      id: 'T03I', chapter: 'Start here', track: FULL, oldScreens: [], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' }, intro: true,
      highlight: 'systems-page-intro', title: 'Projects: start or continue your work',
      narration: 'This page organizes work within the selected workspace. Start a project with the inputs you have, or return to saved work. The overview below explains the journey from defining the application to review and handover.', notes: [], feedback: []
    },
    {
      id: 'T03', chapter: 'Start here', track: FULL, oldScreens: [1, 2], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'how-it-works', title: 'Read the illustrated delivery journey',
      narration: 'Follow the Define, Create and Review bands to understand the six illustrated stages. Named people review the required decisions. MetLife retains responsibility for formal QA, UAT and acceptance after handover.',
      notes: ['The six illustrated stages explain the platform; the {market} POC is the project AIAE builds.'],
      feedback: ['R3 First screen explains how to create the system', 'R2 Visual first screen when there are no systems']
    },
    {
      id: 'T04', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, firstrun: '1', u: '1' },
      highlight: 'prepare-checklist', title: 'Start with your own context',
      narration: '{persona} brings permitted requirements, workflows, test data and field mappings, consent rules and supplied API contracts where relevant. A project can start with partial inputs; unresolved required information holds the affected work.',
      notes: ['Missing inputs can be added later; required gaps hold affected work.'],
      feedback: ['Start without inherited demo scenarios']
    },
    {
      id: 'T05', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, returning: '1', at: 'context.questions' },
      highlight: 'continue-row', title: 'Welcome back: continue where you left off',
      narration: '{persona} returns to the {market} projects. Continue opens the saved project stage; a project with outcome data opens its overview.',
      notes: ['Only projects in the selected workspace appear.'],
      feedback: ['M10 First-time and returning users differ']
    },
    {
      id: 'T06', chapter: 'Start here', track: FULL, oldScreens: [2], page: 'systems', params: { ws: JP, at: 'context.questions' },
      highlight: 'system-card', title: '{market} lead-management POC project card',
      narration: 'The project card shows the current stage, sample progress or business outcomes, and the next action. {persona} can open the project for details.',
      notes: ['Outcome figures and illustrative trends are sample data.'],
      feedback: ['P3 Lead Management Systems with descriptive names']
    },

    /* ---------------------------------------------------------------- 3. Create the system */
    {
      id: 'T07I', chapter: 'Create the system', track: FULL, oldScreens: [], page: 'new-system', params: { step: 'start', ws: JP }, intro: true,
      highlight: 'setup-page-intro', title: 'Project setup: establish the starting context',
      narration: 'Create a project to keep its business purpose and permitted reference material together. The information entered here gives later clarification, requirements and design work a shared starting point.', notes: [], feedback: []
    },
    {
      id: 'T07', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'start', ws: JP },
      highlight: 'start-checklist', title: 'Add the project details and reference inputs',
      narration: 'Enter the project details, confirm the owner and add permitted reference files in the appropriate groups. Use samples to populate the example inputs, and preview or remove files individually before continuing.',
      notes: ['Files can be previewed or removed individually.', '"Use samples" adds {market} sample documents to the appropriate sections.'],
      feedback: ['R3 Remove system-type cards and the market selector', 'R3 Simpler, less busy checklist', 'R3 No warnings after uploading']
    },
    {
      id: 'T10I', chapter: 'Create the system', track: FULL, oldScreens: [], page: 'new-system', params: { step: 'people', ws: JP }, intro: true,
      highlight: 'setup-page-intro', title: 'People: assign review responsibilities',
      narration: 'Choose one default approver for all stages. Expand an individual stage when it needs a different or additional approver. Stage assignments apply only to that stage; every required review still needs a recorded decision.', notes: [], feedback: []
    },
    {
      id: 'T10', chapter: 'Create the system', track: FULL, oldScreens: [3], page: 'new-system', params: { step: 'people', ws: JP },
      highlight: 'approvers', title: 'Choose the default and stage approvers',
      narration: 'Select the person who can approve every stage by default. Keep the stage sections collapsed to use that person throughout, or expand a stage to assign different or additional reviewers. Assigning a person does not record an approval.',
      notes: ['Selecting a person assigns responsibility; it does not record approval.', 'Required reviews hold affected work until the named person decides.'],
      feedback: ['P5 Named approvers']
    },
    {
      id: 'T11I', chapter: 'Create the system', track: FULL, oldScreens: [], page: 'new-system', params: { step: 'repository', ws: JP }, intro: true,
      highlight: 'setup-page-intro', title: 'Repository: define the source-control baseline',
      narration: 'This tab records where the implementation belongs and which baseline it will use. Repository settings provide the reference for later code review; entering them is separate from authorizing access or approving code.', notes: [], feedback: []
    },
    {
      id: 'T11', chapter: 'Create the system', track: FULL, oldScreens: [4], page: 'new-system', params: { step: 'repository', ws: JP },
      highlight: 'repo-card', title: 'Connect GitHub with a personal access token',
      narration: 'Review the GitHub organization, repository and branch settings. Use a Personal Access Token to connect; Use demo token fills an example for this walkthrough. Select Connect GitHub, then Continue, or choose Connect later. The repository baseline still needs its own human review.',
      notes: ['The selected {market} workspace has dedicated repository settings.', '{persona} can connect later; required baseline review remains pending.'],
      feedback: ['R3 Keep the code repository step']
    },

    /* ---------------------------------------------------------------- 4. Build the context */
    {
      id: 'T77I', chapter: 'Build the context', track: FULL, oldScreens: [], page: 'context', params: hero('conversation', 'setup.created'), intro: true,
      highlight: 'context-page-intro', title: 'Clarifications: establish what the application needs',
      narration: 'This tab collects the starting answers that shape the project context. Review the supplied inputs and clarify the intended workflows, data and business outcomes before examining AIAE’s understanding.', notes: [], feedback: []
    },
    {
      id: 'T77', chapter: 'Build the context', track: FULL, oldScreens: [3], page: 'context', params: hero('conversation', 'setup.created', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'clarification-form', title: 'Answer the clarification questions',
      narration: 'Choose an answer approach for each question. Sure opens the answer choices, Other accepts a custom answer, and unresolved inputs retain an owner and next action. These answers establish the starting context for Understanding.',
      notes: ['Questions use the supplied inputs and selected workspace options; they do not prove file contents were extracted.', 'Continue to Understanding saves a questionnaire version and starts reading eligible inputs.'],
      feedback: ['Discovery questions moved from Setup to Clarifications', 'Clarifications come before Understanding']
    },
    {
      id: 'T12', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.analysing', { sys: 'jp-newsletter', ws: JP }), intro: true,
      highlight: 'analysis-timeline', title: 'Processing: prepare the inputs for Understanding',
      narration: 'The Understanding tab first processes the eligible inputs. This sample shows reading progress; the draft Understanding is not visible yet. Select Next to review the completed draft and its supporting evidence.',
      notes: ['Progress follows recorded source states; it is not a live extraction claim.'],
      feedback: ['R2 Show the story stage by stage']
    },
    {
      id: 'T12I', chapter: 'Build the context', track: FULL, oldScreens: [], page: 'context', params: hero('analysis', 'context.ready'), intro: true,
      highlight: 'context-page-intro', title: 'Understanding: review the interpretation of your inputs',
      narration: 'The completed draft brings the supplied evidence and clarification answers together for review. Use this page to check AIAE’s interpretation, inspect the supporting sources and identify decisions that still need attention before drafting the Context Package.', notes: [], feedback: []
    },
    {
      id: 'T13', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', params: hero('analysis', 'context.ready', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'understanding', title: 'Explore topics and their evidence',
      narration: 'Choose a topic from Contents or use Previous and Next. Review its statement, confidence and source links, then expand the supporting evidence. A draft interpretation or a user correction is not approval.',
      notes: ['A source link or user correction is not approval.', '{persona} checks pending inputs and source details before drafting the Context Package.'],
      feedback: ['R3 Keep the understanding in India content', 'R2 Confirm understanding before approval']
    },
    {
      id: 'T14', chapter: 'Build the context', track: FULL, oldScreens: [5], page: 'context', intro: true, params: hero('analysis', 'context.ready', { sys: 'jp-newsletter', ws: JP, focus: 'pending' }),
      highlight: 'pending-inputs', title: 'Pending inputs and decisions',
      narration: 'Questionnaire unknowns retain the named owner and next action. {persona} can record a topic gap’s impact, priority, accountable person and treatment; a deliberate Hold keeps affected drafting pending.',
      notes: ['Missing details show Not recorded until someone enters them.', 'The draft Understanding remains reviewable while inputs are pending.'],
      feedback: ['R3 Neutral "add later" wording']
    },
    {
      id: 'T15', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'clarification-review', title: 'Review the saved clarification answers',
      narration: 'Review the saved answers, their selected approach and available source details. Edit latest answers reopens the questionnaire, and Cancel returns to this review. Saving changes creates a new answer version for Understanding.',
      notes: ['A version selector appears when more than one saved version exists.', 'Version, date and author appear only when recorded; older sample answers may have no provenance.', 'Saving edits creates a questionnaire version without approving the Context Package.'],
      feedback: ['Keep clarification answers reviewable', 'Use one shared conversation path']
    },
    {
      id: 'T16', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('conversation', 'context.questions'),
      highlight: 'clarification-review', title: 'Answers and their evidence',
      narration: 'Review saved clarification answers, their source and the person who supplied them. Edit latest answers to revise the questionnaire together.',
      notes: ['Saved answers feed Understanding.', 'Unresolved inputs keep their owner and next action.'],
      feedback: ['P6 One question at a time', 'R3 System versions as workflows are added']
    },
    {
      id: 'T17', chapter: 'Build the context', track: FULL, oldScreens: [6], page: 'context', params: hero('analysis', 'context.ready'),
      highlight: 'understanding', title: 'Explore the understanding by topic',
      narration: 'Choose a topic from Contents or use Previous and Next. Each topic keeps its synthesis, source links and expandable evidence together; Pending inputs & decisions collects open responsibilities.',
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
      id: 'T20', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', intro: true, params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'context-page-intro', title: 'Context Package: establish the version to review',
      narration: 'This document brings the scope, sources, lead journey, assumptions and open questions into one version. Review its contents before the Data Owner’s decision. Creating a draft does not approve the context.',
      notes: ['Held inputs and pending decisions stay visible; no content is treated as approved by drafting it.'],
      feedback: ['R3 Keep the context package, in India content']
    },
    {
      id: 'T21', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP, doc: 'context-summary' }),
      highlight: 'context-contents', title: 'Contents: inspect the context document',
      narration: 'Use Contents to move between the document’s sections. Check the source basis, journey, assumptions and open questions before returning to the decision area. Keep unresolved items visible rather than treating them as agreed scope.',
      notes: ['A reopened export does not update the project or grant approval.'],
      feedback: ['P9 Plain-language documents']
    },
    {
      id: 'T22', chapter: 'Build the context', track: FULL, oldScreens: [7], page: 'context', params: hero('package', 'context.documents', { sys: 'jp-newsletter', ws: JP }),
      highlight: 'context-gate', title: 'Context decision: review the exact version',
      narration: 'Review what the Context Package approval covers and complete its checks. The Data Owner and Business Owner each approve this exact version. Request changes if the understanding or scope needs correction before Requirements.',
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
      narration: 'For this {market} project, record the exact repository reference and human-reviewed evidence for read access, the working branch, main-branch protection and configured reviewers. Each assigned person signs the current version once, including when one person covers both roles.',
      notes: ['Use sample connection stores local configuration; it does not test remote access.', 'Continue to Requirements appears after every assigned person signs the current baseline. One default approver can complete the decision.'],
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
      id: 'T25I', chapter: 'System home & approvals', track: FULL, oldScreens: [], page: 'system', params: hero('overview', 'context.approved'), intro: true,
      highlight: 'system-page-intro', title: 'Overview: progress and the next action',
      narration: 'The overview brings the current stage, next action and history together. Use it to see where work stands and which decision or input is needed next; the timeline explains the events behind that progress.', notes: [], feedback: []
    },
    {
      id: 'T25', chapter: 'System home & approvals', track: FULL, oldScreens: [5], page: 'system', params: hero('overview', 'context.approved'),
      highlight: 'story-timeline', title: 'The progress so far',
      narration: 'Follow progress through Context, Requirements, Data, Design, Plan, Build and Test. A green check marks a completed stage, and Now identifies the next unfinished stage. After Context is complete, Requirements comes next.',
      notes: [],
      feedback: ['R2 Show the story stage by stage']
    },
    {
      id: 'T28I', chapter: 'Requirements', track: FULL, oldScreens: [], page: 'requirements', params: hero('review', 'requirements.review'), intro: true,
      highlight: 'requirements-page-intro', title: 'Requirements: agree the rules and acceptance checks',
      narration: 'This page defines what the application must do and how each rule will be checked. Review the scope, requirement wording and unresolved decisions before the named owners consider this requirements version.', notes: [], feedback: []
    },
    {
      id: 'T28', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { req: 'REQ-02' }),
      highlight: 'req-card', title: 'Review a requirement and its acceptance check',
      narration: 'Read the highlighted business rule, acceptance check, dependencies and open decision. Inspect the owner and source evidence. Looks right records the review of this requirement; the Business Owner and Technical Owner approve the complete version separately below.',
      notes: [],
      feedback: ['P10 Requirements in business words']
    },
    {
      id: 'T29', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.review', { sheet: 'request-changes' }),
      highlight: 'request-sheet', title: 'Ask for changes',
      narration: 'Use this panel to identify what needs to change and describe the correction in plain words. Check the affected requirements before sending the request. A request does not approve the wording or record a reviewer sign-off.',
      notes: [],
      feedback: ['P11 Change requests in plain words']
    },
    {
      id: 'T30', chapter: 'Requirements', track: FULL, oldScreens: [8], page: 'requirements', params: hero('review', 'requirements.approved'),
      highlight: 'decision-bar', title: 'Approve the requirements version',
      narration: 'Each assigned approver reviews the same requirements version once. One default approver can complete the decision unless additional people are assigned to Requirements. Check scope and outstanding review items, then approve or request changes before continuing to Sources and mapping.',
      notes: ['This is a human decision, not an AIAE approval.'],
      feedback: ['P5 Named approvers']
    },
    /* ---------------------------------------------------------------- 7. Data */
    {
      id: 'T31I', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', intro: true, params: hero('sources', 'data.sources'),
      highlight: 'data-page-intro', title: 'Start with the data sources',
      narration: 'This page identifies the systems that supply, receive or reference lead information. Its purpose is to confirm the field evidence, ownership and permitted use needed before field mapping. Start with the source register, then review what is still missing.',
      notes: [], feedback: []
    },
    {
      id: 'T31', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('sources', 'data.sources'),
      highlight: 'source-grid', title: 'Review the source register',
      narration: 'Read each system’s role, fields, owner and permitted access. Expand a row to inspect its field evidence and review details. Resolve missing ownership or access information before approving the sources and mapping together.',
      notes: [],
      feedback: ['P12 Data sources visible']
    },
    {
      id: 'T31R', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('sources', 'data.sources'),
      highlight: 'data-source-readiness', title: 'Know when sources are ready for mapping',
      narration: 'This review area summarizes whether the source evidence and required decisions are ready. Expand any outstanding items to see what needs attention. Source readiness supports the next step; it does not approve the whole Data stage.', notes: [], feedback: []
    },
    {
      id: 'T32I', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', intro: true, params: hero('mapping', 'data.mapping'),
      highlight: 'data-page-intro', title: 'Understand how fields become a data model',
      narration: 'Field mapping connects source fields to the target data model. Use this page to understand each proposed connection and the rules needed to handle values consistently. The following steps explain mapping readiness, the diagram and individual field details.',
      notes: [], feedback: []
    },
    {
      id: 'T32R', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('mapping', 'data.mapping'),
      highlight: 'mapping-buildability', title: 'Check what the mapping still needs',
      narration: 'The readiness summary separates proposed connections from the decisions still needed to make the mapping usable. Review missing targets, conversion rules and conflicts before the Data Owner and Business Owner sign off.', notes: [], feedback: []
    },
    {
      id: 'T32', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping'),
      highlight: 'mapping-canvas', title: 'Field mapping',
      narration: 'Follow the connections from source fields to target columns. Select a field or connection to inspect its mapping. Check how the source meaning and conversion rules support the intended target value.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T33', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('mapping', 'data.mapping', { item: 'MAP-EMAIL' }),
      highlight: 'mapping-inspector', title: 'Inspect a mapping',
      narration: 'This detail panel identifies the selected source field and target column. Review the proposed connection, its conversion rule and any open conflict before accepting the mapping. Unresolved fields need an explicit decision before sign-off.',
      notes: [],
      feedback: ['P13 Visual data mapping']
    },
    {
      id: 'T33L', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('mapping', 'data.mapping', { panel: 'list' }), intro: true,
      highlight: 'mapping-list', title: 'Mapping list: review connections by system',
      narration: 'The list groups source fields and their proposed target mappings by system. Expand a group to inspect the individual connections and unresolved choices. It offers a readable alternative to following lines in the diagram.', notes: [], feedback: []
    },
    {
      id: 'T33G', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('mapping', 'data.mapping'),
      highlight: 'decision-bar', title: 'Sources and mapping: review the joint approval',
      narration: 'The Data Owner and Business Owner approve sources and field mapping together. Review the source access, field decisions and conversion rules listed in this card. Use Review to inspect each outstanding check and record the agreed decision before approving. Request changes if anything needs revision.', notes: [], feedback: []
    },
    {
      id: 'T34I', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', intro: true, params: hero('flow', 'data.mapping'),
      highlight: 'data-page-intro', title: 'Understand the end-to-end data flow',
      narration: 'This page explains how lead information moves through the intended process, from capture to handoff. Its purpose is to make the stages and their dependencies understandable before reviewing the database design. Start with the overview, then follow the journey.',
      notes: [], feedback: []
    },
    {
      id: 'T34', chapter: 'Data', track: FULL, oldScreens: [9], page: 'data', params: hero('flow', 'data.mapping'),
      highlight: 'lead-flow', title: 'Data flow',
      narration: 'Read the journey from left to right: capture, matching and consent checks lead into the intended journey and handoff. The source and destination summaries explain which systems supply and receive information.',
      notes: [],
      feedback: ['P4 Show the lead flow']
    },
    {
      id: 'T34C', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('flow', 'data.mapping', { panel: 'stages' }), intro: true,
      highlight: 'data-flow-contracts', title: 'Stage contracts: inspect what each stage reads and writes',
      narration: 'Read each stage’s responsibility, inputs and outputs. These contracts define the information needed at each handoff, including dependencies and hold paths. Review the stage details before approving the complete data flow.', notes: [], feedback: []
    },
    {
      id: 'T34G', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('flow', 'data.mapping'),
      highlight: 'decision-bar', title: 'Data flow: approve the reviewed stages',
      narration: 'The Data Owner and Technical Owner approve the flow together. Use Review to inspect the stage responsibilities, rules and hold paths and record the agreed decisions. Approval requires the field mapping decision and review of every stage before the ER diagram can proceed.', notes: [], feedback: []
    },
    {
      id: 'T35I', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', intro: true, params: hero('model', 'data.model'),
      highlight: 'data-page-intro', title: 'Understand the database design',
      narration: 'The ER diagram describes how the intended data is organized into tables and relationships. Use this page to understand the structure and its protection requirements. This is a design review; displaying a diagram does not create or change a database.',
      notes: [], feedback: []
    },
    {
      id: 'T35', chapter: 'Data', track: FULL, oldScreens: [10], page: 'data', params: hero('model', 'data.model'),
      highlight: 'erd', title: 'Read the diagram’s keys and relationships',
      narration: 'Use Business names for a plain-language view, or Technical schema to inspect primary and foreign keys. Follow the relationship lines between entities to understand how records connect. These are proposed structures, not a running database.',
      notes: [],
      feedback: ['P14 Database design']
    },

    {
      id: 'T35P', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('model', 'data.model'),
      highlight: 'protection', title: 'Review the data protection requirements',
      narration: 'Review the protection requirements alongside the table and relationship design. Check the controls, responsible owners and Compliance confirmation before the Data Owner and Technical Owner approve the data model.',
      notes: [], feedback: []
    },
    {
      id: 'T35G', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('model', 'data.model'),
      highlight: 'decision-bar', title: 'Data model: approve the structure and protection',
      narration: 'The Data Owner and Technical Owner approve the tables, keys, relationships and protection requirements. Use Review to inspect the checklist and record the agreed decisions, including the Compliance reference, before each named owner signs this model version.', notes: [], feedback: []
    },
    {
      id: 'T30I', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', intro: true, params: hero('cases', 'data.approved'),
      highlight: 'data-page-intro', title: 'Understand the proposed test coverage',
      narration: 'This page organizes proposed test cases by requirement so reviewers can check what will be tested and what result is expected. Start with how approved expected results are protected, then review the proposed coverage, UAT planning and named sign-off responsibilities.',
      notes: [], feedback: []
    },
    {
      id: 'T30C', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('cases', 'data.cases', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-lock', title: 'Protect approved expected results',
      narration: 'Approving the Test Specification locks the expected results for that version. A coding agent cannot change a test simply to make its code pass. A controlled new draft preserves the earlier record and requires renewed approval.',
      notes: [],
      feedback: ['Flow stage 6 · Locked expected results']
    },
    {
      id: 'T30A', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('cases', 'data.approved', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-list', title: 'Proposed cases for every requirement',
      narration: 'Each tile groups proposed scenarios and cases under a requirement. Open a tile to review the case types and expected results. Human reviewers must confirm applicability, source evidence and test-data responsibility before approval; these proposals are not executed test results.',
      notes: [],
      feedback: ['Flow stage 6 · Approve test and UAT cases']
    },
    {
      id: 'T30D', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('cases', 'data.cases', { sys:'jp-newsletter', ws:JP }),
      highlight: 'uat-draft', title: 'A draft UAT sheet, not executed UAT',
      narration: 'Open the draft UAT planning sheet to review the cases, inputs and expected results. These planning rows support MetLife’s separate formal UAT process; they do not represent executed UAT results.',
      notes: [],
      feedback: ['Flow stage 6 · Draft UAT sheet']
    },
    {
      id: 'T30B', chapter: 'Data', track: FULL, oldScreens: [], page: 'data', params: hero('cases', 'data.approved', { sys:'jp-newsletter', ws:JP }),
      highlight: 'cases-decision', title: 'Two named decisions for one version',
      narration: 'Review the approval scope and checks for this Test Specification. Each assigned approver reviews the exact case-set version once. One default approver can complete the decision unless additional people are assigned to Data. Once every required person approves, the expected results are locked and the workflow can continue to Design.',
      notes: [],
      feedback: ['Flow stage 6 · QA Lead gate']
    },

    /* ---------------------------------------------------------------- 8. Design & prototype */
    {
      id: 'T36', chapter: 'Design & prototype', track: FULL, oldScreens: [11], page: 'design', intro: true, params: hero('architecture', 'design.done'),
      highlight: 'design-page-intro', title: 'Design: from requirements to a proposed solution',
      narration: 'Design turns the agreed requirements and data design into architecture and screen proposals. Start with how the system works, then review its hosting and AI choices. After that, explore the screens and check coverage before sign-off.',
      notes: [],
      feedback: ['R2 Context first, then artifacts', 'P16 Derived from Data stage']
    },
    {
      id: 'T38D', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done'),
      highlight: 'arch-canvas', title: 'System architecture: how a lead is handled',
      narration: 'Follow the proposed flow from lead capture through identity matching, consent checks and journey decisions to handoff. The components show who does what; the connections show how the parts work together.', notes: [], feedback: []
    },
    {
      id: 'T39', chapter: 'Design & prototype', track: FULL, oldScreens: [12], page: 'design', params: hero('architecture', 'design.done', { node: 'consent' }),
      highlight: 'node-inspector', title: 'Component details: purpose and requirements',
      narration: 'This panel explains the selected consent component, the data it uses and the requirements it supports. Use these details to check that the proposed responsibility matches the business rule.',
      notes: [],
      feedback: ['P16 Architecture diagram', 'P16 Node inspector traceability']
    },
    {
      id: 'T38II', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', intro: true, params: hero('architecture', 'design.done', { kind: 'infrastructure' }),
      highlight: 'arch-canvas', title: 'Infrastructure: hosting, storage and security',
      narration: 'Read the diagram in layers: entry and identity controls at the top, application services and storage in the middle, and connected systems and monitoring below. These are proposed services for technical review, not deployed resources.', notes: [], feedback: []
    },
    {
      id: 'T43BI', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', intro: true, params: hero('architecture', 'design.done', { kind: 'ai' }),
      highlight: 'arch-canvas', title: 'AI architecture: models, orchestration and controls',
      narration: 'Follow the proposed AI components and their connections to understand where models, retrieval and orchestration fit. Review the guardrails and tracing controls around them, then check the access request notes before confirming the architecture review.', notes: [], feedback: []
    },
    {
      id: 'T43AB', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', { kind: 'ai', support: 'access' }),
      highlight: 'it-ticket-content', title: 'Access requests: prepare the support handoff',
      narration: 'Review the request scope, responsible owner and access details for the selected service. Use these notes to prepare the MetLife support handoff and keep the approval reference with the work that needs it.',
      notes: [],
      feedback: ['v2.3 00a Manual support requests']
    },
    {
      id: 'T43AR', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('architecture', 'design.done', {kind:'ai'}),
      highlight: 'architecture-review', title: 'Architecture review: confirm the reviewed proposal',
      narration: 'Confirm that the system architecture, infrastructure architecture, AI architecture and access requirements have been reviewed. Mark architecture reviewed records this review for the version and allows the prototype review to follow. The Plan and prototype approvals remain separate decisions.', notes: [], feedback: []
    },
    {
      id: 'T40I', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', intro: true, params: hero('prototype', 'design.done'),
      highlight: 'design-page-intro', title: 'Prototype and review: agree the screen experience',
      narration: 'This page brings the proposed customer, advisor and manager screens together with their review. Explore the screens, check their links to requirements, resolve feedback and then review the Design decision.', notes: [], feedback: []
    },
    {
      id: 'T43D', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'design-history-control', title: 'History and inputs: check the version being reviewed',
      narration: 'Open History & inputs to inspect earlier versions, review records and the inputs behind this design. Use these records to understand what changed and which approved inputs support the current version.',
      notes: [],
      feedback: ['v2.2 04c SAD', 'P16 Architecture-gated']
    },
    {
      id: 'T40', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-versions', title: 'Screen gallery: choose a role and preview a screen',
      narration: 'Use the role filters to focus on customer, advisor or manager screens. Open a screen to inspect it, or use Open full prototype to explore the application. Request change starts feedback about the selected screen.',
      notes: [],
      feedback: ['R2 Prototype iterations by chat', 'P16 Requirement traceability']
    },
    {
      id: 'T42', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'prototype', intro: true, params: { sys: HERO, v: '3', at: 'design.done', screen: 'message-templates' },
      highlight: 'prototype-app', title: 'Try the sample application',
      narration: 'Use the screen selector to explore the proposed customer journey, consent, lead details and handoff. Try the visible controls to understand the experience, then return to Design review. This sample does not contact customers or record approval.',
      notes: [],
      feedback: ['R2 Prototype opens in a new tab']
    },
    {
      id: 'T43C', chapter: 'Design & prototype', track: FULL, oldScreens: [], page: 'design', params: hero('prototype', 'design.done', {section:'review'}),
      highlight: 'coverage-matrix', title: 'Coverage: connect each requirement to the design',
      narration: 'Review each requirement and its linked status. Confirm that every approved requirement is represented in the prototype before sign-off. Use the review summary alongside the coverage list to return to architecture or open the screen prototype.',
      notes: [],
      feedback: ['v2.2 04c Registration', 'P16 Architecture-gated']
    },
    {
      id: 'T41', chapter: 'Design & prototype', track: FULL, oldScreens: [13], page: 'design', params: hero('prototype', 'design.done'),
      highlight: 'prototype-chat', title: 'Comments: resolve review feedback',
      narration: 'After reviewing the screens and requirement coverage above, add a comment about a screen or component here. Keep feedback and its resolution with the Design version so reviewers can settle outstanding issues before sign-off.',
      notes: [],
      feedback: ['R2 Prototype iterations by chat', 'P16 Affected requirements']
    },
    {
      id: 'T43E', chapter: 'Design & prototype', track: FULL, oldScreens: [14], page: 'design', params: hero('prototype', 'design.done', {section:'review'}),
      highlight: 'design-gate', title: 'Design sign-off: approve the reviewed version',
      narration: 'The assigned approvers review this prototype version, its screens, requirement coverage and comments. One default approver can complete the decision. When additional reviewers are assigned, each person approves once. Check the scope, then approve or request changes.',
      notes: [],
      feedback: ['v2.2 04c ARB']
    },

    /* ---------------------------------------------------------------- 9. Plan */
    {
      id: 'T45I', chapter: 'Plan', track: FULL, oldScreens: [], page: 'plan', intro: true, params: hero('plan', 'plan.review'),
      highlight: 'plan-page-intro', title: 'Build plan: turn the design into work',
      narration: 'This page organizes the proposed build into tasks, phases and dependencies. Review what will be delivered and the boundaries of each task, then check the scenario coverage before the Plan decision. These estimates describe planned work, not a completed build.', notes: [], feedback: []
    },
    {
      id: 'T45', chapter: 'Plan', track: FULL, oldScreens: [15, 16], page: 'plan', params: hero('plan', 'plan.review'),
      highlight: 'requirement-plan', title: 'Build tasks: review one phase at a time',
      narration: 'Select a phase and expand a task to review its description, owner, estimate and linked requirements. Check implementation details and dependencies before agreeing to the task boundaries.', notes: [], feedback: []
    },
    {
      id: 'T45D', chapter: 'Plan', track: FULL, oldScreens: [], page: 'plan', intro: true, params: hero('plan', 'plan.review', { tab: 'dependencies' }),
      highlight: 'plan-dependencies', title: 'Dependencies: understand the build order',
      narration: 'Check which tasks must finish before another can begin. Review shared prerequisites and the order of work so the build can proceed without conflicting changes. These are planned dependencies, not execution progress.', notes: [], feedback: []
    },
    {
      id: 'T45R', chapter: 'Plan', track: FULL, oldScreens: [], page: 'plan', intro: true, params: hero('plan', 'plan.review', { tab: 'risks' }),
      highlight: 'plan-risks', title: 'Risks and scope: agree the boundaries',
      narration: 'Review the assumptions, risks and scope boundaries shown here. Resolve missing inputs and unclear responsibilities before Plan approval. This view explains what the plan depends on and what needs confirmation.', notes: [], feedback: []
    },
    {
      id: 'T47I', chapter: 'Plan', track: FULL, oldScreens: [], page: 'plan', intro: true, params: hero('tests', 'plan.review'),
      highlight: 'plan-page-intro', title: 'Test scenarios: check what will be verified',
      narration: 'This page connects requirements, scenarios and proposed build tasks. Use the coverage tiles to inspect the expected checks, then review the Plan decision. Expected results are managed in Data · Test cases; Plan does not rewrite them.', notes: [], feedback: []
    },
    {
      id: 'T47', chapter: 'Plan', track: FULL, oldScreens: [17], page: 'plan', params: hero('tests', 'plan.review'),
      highlight: 'scenarios', title: 'Coverage: trace requirements to expected checks',
      narration: 'Each tile summarizes the scenarios, cases and build tasks linked to a requirement. Open a tile to inspect its inputs and expected results in Data · Test cases. Coverage explains the planned checks; results are reviewed later in Test.', notes: [], feedback: []
    },
    {
      id: 'T47A', chapter: 'Plan', track: FULL, oldScreens: [], page: 'plan', params: hero('tests', 'plan.review'),
      highlight: 'plan-review-preview', title: 'Plan review: approve the agreed work',
      narration: 'Review the Build plan scope and its prerequisite checks. Each assigned person approves the same version once. A single default approver is sufficient unless additional reviewers are configured for Plan. Request changes if tasks, dependencies or coverage need revision.', notes: [], feedback: []
    },

    {
      id: 'T47PI', chapter: 'Deployed preview', track: FULL, oldScreens: [], page: 'design', params: hero('preview', 'plan.approved'), intro: true,
      highlight: 'preview-page-intro', title: 'Deployed preview: review readiness and acceptance',
      narration: 'This page connects an approved plan and prototype with the environment prerequisites and Business Owner’s preview review. Check readiness first, then inspect the example preview record. This walkthrough does not deploy an application.', notes: [], feedback: []
    },
    {
      id: 'T47B', chapter: 'Deployed preview', track: FULL, oldScreens: [], page: 'design', params: hero('preview', 'plan.approved'),
      highlight: 'preview-build', title: 'Preview readiness: check the prerequisites',
      narration: 'Read the preparation checklist and any blockers. The current Plan, permitted access and approved development capacity must be ready before a preview can be built in an execution-enabled environment. No container is built by this tour.',
      notes: ['This is the second prototype approval. Stage 04 approved the click-through design and deployed nothing.'],
      feedback: ['v2.2 06b Prepare prototype container']
    },
    {
      id: 'T47C', chapter: 'Deployed preview', track: FULL, oldScreens: [], page: 'design', params: hero('preview', 'build.provisioning'),
      highlight: 'preview-approval', title: 'Preview acceptance: inspect the example record',
      narration: 'This bar records the Business Owner’s acceptance of a specific preview version. Its readiness checks cover the approved Build plan, preview access, completed build and architecture conditions. The sample is already accepted; viewing this record does not create a new approval or grant access.',
      notes: [],
      feedback: ['v2.2 06c Approve deployed prototype']
    },

    /* ---------------------------------------------------------------- 10. Build */
    {
      id: 'T48', chapter: 'Build', track: FULL, oldScreens: [18, 19, 20], page: 'build', intro: true, params: hero('build', 'build.running'),
      highlight: 'build-page-intro', title: 'Build candidate: prepare a version for review',
      narration: 'This workspace connects the approved Plan to a versioned candidate. Review its source snapshots, permitted files and proposed changes, then follow the independent review of the candidate and its development checks.', notes: [], feedback: []
    },
    {
      id: 'T48T', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('build', 'build.running'),
      highlight: 'task-timeline', title: 'Task contracts: keep changes within the Plan',
      narration: 'Expand a task to review its owner, dependencies and permitted files. Then use View contract to inspect its requirements and protected case links. These boundaries define what belongs in the candidate; they are not evidence that the task has run.', notes: [], feedback: []
    },
    {
      id: 'T51', chapter: 'Build', track: FULL, oldScreens: [21], page: 'build', intro: true, params: hero('changes', 'build.review'),
      highlight: 'build-page-intro', title: 'What changed: review the proposed candidate',
      narration: 'This page brings the changed files, code differences and candidate review together. Start with the manifest, inspect the proposed code, then follow the sample finding and correction. Repository changes are not applied by this walkthrough.', notes: [], feedback: []
    },
    {
      id: 'T51M', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review'),
      highlight: 'change-cards', title: 'Change manifest: trace each file to its task',
      narration: 'Check which files are added, modified or deleted and the task, requirement and case references attached to each change. Select a file to inspect it in the code area below.', notes: [], feedback: []
    },
    {
      id: 'T52C', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review'),
      highlight: 'code-editor', title: 'Code review: inspect the exact differences',
      narration: 'Select a file to compare added and removed lines in the diff, or switch to Full file. Unified and Split change the layout; Open in code editor shows the file with its linked review. Check the proposed code against the task contract.', notes: [], feedback: []
    },
    {
      id: 'T52D', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { demoStage: 'failure' }),
      highlight: 'ai-checks', title: 'Earlier finding: why the consent correction was needed',
      narration: 'Before the correction, Candidate 01’s sample check showed missing permission reaching the contact route. The fixed expected result is to hold contact. This earlier finding explains the correction; no runtime check executes here.', notes: [], feedback: []
    },
    {
      id: 'T52E', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { demoStage: 'correction' }),
      highlight: 'ai-finding', title: 'Sample correction: fix the guard, keep the test',
      narration: 'The proposed correction holds contact when permission is missing. The expected result stays unchanged, along with human-owned changes and supplied scores. The implementation is corrected instead of weakening the test.', notes: [], feedback: []
    },
    {
      id: 'T52F', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('changes', 'build.review', { demoStage: 'review' }),
      highlight: 'ai-review', title: 'Independent review: assess the corrected version',
      narration: 'The assigned approvers review the corrected candidate, prior finding and development checks. Each person approves the exact candidate version once. Request changes if the implementation or its evidence needs further work before continuing.', notes: [], feedback: []
    },
    {
      id: 'T51AI', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', intro: true, params: hero('pipeline', 'build.review'),
      highlight: 'build-page-intro', title: 'Task pipeline: understand the work by phase',
      narration: 'This page organizes the Plan-bound tasks into phases so reviewers can understand the order and readiness of the work. Use it to distinguish a proposed patch from the checks and approvals still needed before execution.', notes: [], feedback: []
    },
    {
      id: 'T51A', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('pipeline', 'build.review'),
      highlight: 'task-pipeline', title: 'Pipeline status: separate proposals from check results',
      narration: 'Read the dependencies, proposed-patch status and check status for each task. A proposed change does not mean its checks passed. Tasks sharing files must follow the agreed ordering before their candidates advance.', notes: [], feedback: []
    },
    {
      id: 'T52AI', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', intro: true, params: hero('sandbox-build', 'build.sandboxBuilt'),
      highlight: 'build-page-intro', title: 'Environment readiness: review the execution boundary',
      narration: 'This page explains the isolated environment and approvals needed before the candidate can run. Review the workspace and database boundaries, then confirm the required access and execution readiness.', notes: [], feedback: []
    },
    {
      id: 'T52A', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('sandbox-build', 'build.sandboxBuilt'),
      highlight: 'build-runtime-steps', title: 'Execution readiness: inspect the steps still required',
      narration: 'Read the runtime and schema steps and their Not run status. Check the listed readiness requirements before execution can begin. This separates a reviewed candidate from a running application and a verified database.', notes: [], feedback: []
    },
    {
      id: 'T52BI', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', intro: true, params: hero('sample-data', 'build.sampleDataReady'),
      highlight: 'build-page-intro', title: 'Test inputs: preserve repeatable checks',
      narration: 'This page explains the sample inputs linked to the candidate’s checks. Its purpose is to preserve the expected behavior as the implementation changes. Review the fixtures before continuing to independent Test.', notes: [], feedback: []
    },
    {
      id: 'T52B', chapter: 'Build', track: FULL, oldScreens: [], page: 'build', params: hero('sample-data', 'build.sampleDataReady'),
      highlight: 'sample-data-generator', title: 'Fixtures: check consent, duplicates and supplied scores',
      narration: 'Review the missing-consent, duplicate and supplied-score examples alongside their protected case links. Keep the inputs and expected outcomes fixed when correcting code. These illustrative fixtures do not create application records.', notes: [], feedback: []
    },

    /* ---------------------------------------------------------------- 11. Test */
    {
      id: 'T53I', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', intro: true, params: hero('running', 'test.running', { run: '1' }),
      highlight: 'test-page-intro', title: 'Task tests: compare behavior with the approved cases',
      narration: 'This page compares the candidate from Build with the approved test expectations. Start with the result summary, inspect the consent finding, then explore requirement coverage. The walkthrough uses sample results; it does not execute tests.', notes: [], feedback: []
    },
    {
      id: 'T53', chapter: 'Test', track: FULL, oldScreens: [22, 23, 24], page: 'test', params: hero('running', 'test.running', { run: '1' }),
      highlight: 'scenario-progress', title: 'Results: distinguish passed, failed and untested',
      narration: 'Read Passed, Failed, Blocked and Not run separately. Blocked and not-run cases are not counted as passed. Check which candidate and run the summary describes before interpreting the result.', notes: [], feedback: []
    },
    {
      id: 'T54', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('running', 'test.running', { run: '1' }),
      highlight: 'failed-case', title: 'Finding: compare expected and observed behavior',
      narration: 'Inspect the consent case’s inputs, fixed expected result and sample observation. Missing or withdrawn consent must hold contact. Use the finding to understand what needs correction without weakening the approved expectation.', notes: [], feedback: []
    },
    {
      id: 'T55', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('running', 'test.running', { run: '1' }),
      highlight: 'coverage', title: 'Coverage: inspect cases by requirement',
      narration: 'Select a requirement, then open a case to read its steps, inputs and expected result. Case details keep run history available, so a later retest does not erase the original result.', notes: [], feedback: []
    },
    {
      id: 'T56I', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', intro: true, params: hero('final', 'test.fixed', { run: '2' }),
      highlight: 'test-page-intro', title: 'Final testing: review the retest and system-wide checks',
      narration: 'This page follows the bounded correction into a retest, then checks the wider system. Review the run comparison first and the final-check categories below it. Untested work stays visible rather than being treated as passed.', notes: [], feedback: []
    },
    {
      id: 'T56A', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('final', 'test.fixed', { run: '2' }),
      highlight: 'retest-history', title: 'Retest: preserve the first result and the expectation',
      narration: 'Candidate 03 corrects the send path while keeping the approved expected result unchanged. Run 1 remains visible and eligible cases are retested in Run 2. Cases without the required prerequisites remain blocked or not run.', notes: [], feedback: []
    },
    {
      id: 'T56S', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('final', 'test.fixed', { run: '2' }),
      highlight: 'final-testing', title: 'System checks: review outcomes and remaining holds',
      narration: 'Review the regression, journey, integration, accessibility, security and recovery checks. Read each result with its evidence or blocking reason. A blocked or not-run system check is still open, even after the consent retest passes.', notes: [], feedback: []
    },
    {
      id: 'T56EI', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', intro: true, params: hero('evidence', 'test.evidence'),
      highlight: 'test-page-intro', title: 'Evidence report: assemble the review record',
      narration: 'This report brings the candidate, both runs, requirement coverage and unresolved items into one review record. Inspect the evidence and its limits before handover. The candidate approval belongs to Build; this report does not add another approval gate.', notes: [], feedback: []
    },
    {
      id: 'T56D', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('evidence', 'test.evidence'),
      highlight: 'evidence-toc', title: 'Report contents: find results and open items',
      narration: 'Use Contents to reach the report sections. Check requirement coverage and the reasons, owners and next actions attached to unresolved cases. This keeps the limits of the evidence visible alongside the reported passes.', notes: [], feedback: []
    },
    {
      id: 'T56', chapter: 'Test', track: FULL, oldScreens: [25], page: 'test', params: hero('evidence', 'test.evidence'),
      highlight: 'test-review', title: 'Evidence readiness: review results and open items',
      narration: 'Review the evidence readiness, the corrected finding and the cases still untested. Keep open items, owners and next actions attached to the handover. This section summarizes the evidence; the Build candidate approval remains a separate earlier decision.', notes: [], feedback: []
    },
    {
      id: 'T56H', chapter: 'Test', track: FULL, oldScreens: [], page: 'test', params: hero('evidence', 'test.evidence'),
      highlight: 'test-handoff', title: 'Handover: keep the candidate and open items together',
      narration: 'Use the sample handover link to inspect the candidate and its evidence together. Open items stay attached, and MetLife carries out its own SIT, QA and UAT. Copying or opening the link is not acceptance; nothing is sent by this walkthrough.', notes: [], feedback: []
    },

    /* ---------------------------------------------------------------- 12. Handover */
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
      narration: 'Back on the portfolio: the India Lead Management System in use, with what is waiting for Priya.',
      notes: [],
      feedback: ['P3 Lead Management Systems']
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
    'T00I', 'T01', 'T03I', 'T03', 'T07I', 'T07', 'T10I', 'T10', 'T11I', 'T11',
    'T77I', 'T77', 'T12', 'T12I', 'T13', 'T14', 'T15', 'T20', 'T21', 'T22',
    'T25I', 'T25', 'T28I', 'T28', 'T30', 'T31I', 'T31', 'T31R', 'T32I', 'T32R',
    'T32', 'T33', 'T33L', 'T33G', 'T34I', 'T34', 'T34C', 'T34G', 'T35I', 'T35', 'T35P', 'T35G', 'T30I',
    'T30C', 'T30A', 'T30D', 'T30B', 'T36', 'T38D', 'T39', 'T38II', 'T43BI', 'T43B',
    'T43AB', 'T43AR', 'T40I', 'T43D', 'T40', 'T42', 'T43C', 'T41', 'T43E', 'T45I', 'T45',
    'T45D', 'T45R', 'T47I', 'T47', 'T47A', 'T47PI', 'T47B', 'T47C', 'T48', 'T48T',
    'T51', 'T51M', 'T52C', 'T52D', 'T52E', 'T52F', 'T51AI', 'T51A', 'T52AI', 'T52A',
    'T52BI', 'T52B', 'T53I', 'T53', 'T54', 'T55', 'T56I', 'T56A', 'T56S', 'T56EI',
    'T56D', 'T56', 'T56H',
  ];
  AIAE.defineTourSteps(allSteps.filter(function (step) {
    return included.indexOf(step.id) !== -1 && allSteps.indexOf(step) <= allSteps.findIndex(function (s) { return s.id === 'T56H'; }) && step.chapter !== 'Monitoring' && step.chapter !== 'Next version';
  }).map(function (step) {
    var clean = Object.assign({}, step);
    delete clean.actions;
    return clean;
  }));
})();
