/* AIAE Lead Nurturing — data/coach.js. Owner: package A3 (Workflow C may refine wording).
 * First-visit coach marks (design_journey_messaging.md §4, "First-time" column), shown once per key by AIAE.ui.coach.
 * Key = "<page>.<view>" (or "<page>" for pages without views). The shell shows a key automatically about 1 s after a view
 * opens for the first time, only when at least one target is on screen, never while the Demo tour panel is open,
 * and never with ?coach=0. Help → "Show tips again" clears the seen flags. target = a data-tour key (CONTRACT §8). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  function s(target, title, body) { return { target: target, title: title, body: body }; }

  AIAE.defineCoach({
    /* workspace pages */
    'systems': [
      s('how-it-works', 'How AIAE works', 'Seven steps from your documents to a tested system. You approve every stage.'),
      s('prepare-checklist', 'Prepare before you start', 'Have these ready if you can. Anything missing can be described in words or added later.'),
      s('system-card', 'Your lead nurturing systems', 'Each card shows the stage, how far along it is and what is needed next.'),
      s('continue-row', 'Pick up where you left off', 'Go straight back to the exact step you were on.')
    ],
    'approvals': [
      s('approvals-list', 'What is an approval?', 'A named person signs off a stage. Each row says what approving unlocks.')
    ],
    'workspace': [
      s('members', 'Access comes from SSO groups', 'Roles decide who can create, review and approve in this workspace.')
    ],

    /* new lead nurturing system */
    'new-system.start': [
      s('start-checklist', 'Add what you have', 'Upload or describe each item in a sentence. Nothing here blocks you; anything else can be added later.')
    ],
    'new-system.setup': [
      s('setup-questions', 'Answer what you know', 'Pick chips, type your answer in your own words, or add a document. "Not sure" means AIAE asks later.'),
      s('flow-preview', 'Watch your lead flow appear', 'The preview updates as you answer.'),
      s('channel-chips', 'Channels follow market rules', 'Options marked Future are not available for this market yet.')
    ],
    'new-system.people': [
      s('approvers', 'Who approves each step', 'Filled in from your workspace. Change them only if this system needs different people.')
    ],
    'new-system.repository': [
      s('repo-card', 'Connect the repository', 'AIAE keeps the code here on its own branch. Next, it reads your documents.')
    ],

    /* system home */
    'system.overview': [
      s('next-step', 'Your next step', 'One clear action, based on where this system is.'),
      s('lifecycle-rail', 'The lifecycle', 'Every stage with its progress. Locked stages say what unlocks them.'),
      s('explorer', 'Files', 'Your inputs, what AIAE created and every conversation.'),
      s('ask-aiae', 'Ask AIAE', 'Questions about this stage, answered from your documents. AIAE never approves anything.')
    ],
    'system.settings': [
      s('repo-settings', 'Repository settings', 'Changes that would reset approvals show exactly which ones first.')
    ],

    /* context */
    'context.analysis': [
      s('understanding', 'Check what AIAE understood', 'Each fact shows where it came from. Mark it "Looks right" or correct it.'),
      s('still-need', 'What is still missing', 'Add these if you have them, or tell AIAE you don\'t.'),
      s('finish-uploading', 'Start the conversation', 'When you have added what you can, AIAE asks about the rest, one question at a time.')
    ],
    'context.questions': [
      s('question-card', 'One question at a time', 'Pick a quick reply, type your own answer or skip. Skipped questions become open items.'),
      s('context-panel', 'Context so far', 'Fills in as you answer, with where each fact came from.'),
      s('explorer', 'Your files', 'Open Files to see your inputs and what AIAE has drafted.')
    ],
    'context.documents': [
      s('ai-docs', 'AIAE wrote these', 'Open each one to check it. Every claim cites its source.'),
      s('context-gate', 'Send for data approval', 'The Data Owner approves how your inputs are used.')
    ],

    /* requirements */
    'requirements.review': [
      s('req-card', 'Read each requirement', 'Mark it "Looks right" or suggest a change. Chips show the flow step and the source.'),
      s('open-questions', 'Open questions', 'Answer them one at a time. Each answer updates the requirement it affects.'),
      s('decision-bar', 'What approving means', 'Approving unlocks data design. Only the named Business Owner can approve.')
    ],

    /* data */
    'data.sources': [
      s('source-grid', 'Confirm each source', 'Check what really exists before mapping.'),
      s('discovery-panel', 'Data discovery', 'An honest list of what exists, what is linked to a lead and what is missing.')
    ],
    'data.mapping': [
      s('mapping-canvas', 'Follow the lines', 'Dashed lines are AIAE\'s suggestions, solid lines are confirmed and red marks a conflict. Click a line to check it.'),
      s('unmapped-tray', 'Not mapped yet', 'Fields AIAE could not match wait here.')
    ],
    'data.flow': [
      s('lead-flow', 'One lead, end to end', 'See which data each step of the flow uses.')
    ],
    'data.model': [
      s('erd', 'Business or technical view', 'Switch views to see the records in plain words or as tables.'),
      s('protection', 'Data protection', 'The Data Owner checks each item before approval.')
    ],

    /* design */
    'design.start': [
      s('design-inputs', 'Built from approved work', 'Design uses only what has already been approved.'),
      s('agent-cards', 'Two agents at once', 'The architecture and the prototype are drafted side by side.')
    ],
    'design.architecture': [
      s('arch-tabs', 'Choose a view', 'Each tab says what it shows. Start with the lead journey.'),
      s('arch-canvas', 'Click any part', 'See what it does and which requirements it meets.')
    ],
    'design.prototype': [
      s('prototype-versions', 'Versions', 'Each change you ask for becomes a new version.'),
      s('prototype-chat', 'Ask for a change', 'Describe it in plain words. AIAE plans it and builds the next version.'),
      s('open-prototype', 'Open in a new tab', 'Try the prototype as a customer, an advisor or a campaign manager.')
    ],
    'design.review': [
      s('coverage-matrix', 'Coverage', 'Every requirement should appear in both the architecture and the prototype.')
    ],

    /* plan */
    'plan.generate': [
      s('plan-inputs', 'Approved inputs only', 'The plan starts from the inputs listed here.')
    ],
    'plan.plan': [
      s('capabilities', 'What the system will do', 'Every item traces back to an approved requirement.'),
      s('timeline', 'When', 'The build phases and the approval at the end of each.'),
      s('needs-from-you', 'Needs from you', 'Decisions or files the plan is waiting for.')
    ],
    'plan.tests': [
      s('scenarios', 'A situation and an expected result', 'Each test reads as Given, When, Then.')
    ],

    /* build */
    'build.sandbox': [
      s('safety-facts', 'What is a sandbox?', 'A private, temporary copy that uses sample data only. No customers are contacted.')
    ],
    'build.guardrails': [
      s('guardrails', 'Safety rules', 'Locked to what was approved. Changing one shows which tests must run again.')
    ],
    'build.build': [
      s('task-timeline', 'Built step by step', 'The build follows the lead flow. Nothing is released until you review the changes.')
    ],
    'build.changes': [
      s('change-cards', 'Summary first', 'What changed, by flow step. The code is in the next tab.')
    ],

    /* test */
    'test.results': [
      s('verdict', 'One verdict', 'Business numbers first, then the details.')
    ],
    'test.issue': [
      s('issue-decision', 'You decide', 'What happened, why, and the fix AIAE proposes.')
    ],
    'test.evidence': [
      s('evidence-toc', 'The evidence report', 'Everything approvers need, for the exact version tested.')
    ],

    /* user testing, hand-over, monitoring, change */
    'uat.release': [
      s('release-stepper', 'Four steps', 'Review the evidence, approve, set up the test app, invite testers.')
    ],
    'uat.testing': [
      s('test-app', 'Try the test app', 'Sample data only. Report anything wrong on the exact screen.'),
      s('signoff-panel', 'Sign-off', 'Possible when every scenario passes and no issues are open.')
    ],
    'go-live.readiness': [
      s('readiness-ring', 'Readiness', 'Every item is done before the release is approved.'),
      s('handover-package', 'Hand-over package', 'Notes, runbook and roll-back in one place.')
    ],
    'operations.overview': [
      s('funnel', 'How leads move', 'From sign-up to advisor handoff.'),
      s('suggestions', 'Suggestions', 'AIAE proposes; the Business Owner decides.')
    ],
    'operations.health': [
      s('pipeline-map', 'Each step of the flow', 'Colour shows health. Select a step for details.')
    ],
    'operations.campaigns': [
      s('campaign-funnel', 'Where leads stall', 'Each suggestion shows its evidence and confidence.')
    ],
    'change.scope': [
      s('change-chat', 'Version 1 keeps running', 'AIAE builds and tests the change separately. You choose when to release it.'),
      s('what-changes', 'What changes', 'The affected requirement and flow step.')
    ]
  });
})();
