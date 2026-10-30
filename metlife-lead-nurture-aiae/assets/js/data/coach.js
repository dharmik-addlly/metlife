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
      s('how-it-works', 'How AIAE works', 'Seven steps from your documents to a tested system. You approve key gates.'),
      s('prepare-checklist', 'Prepare before you start', 'Have these ready if you can. Anything missing can be described in words or added later.'),
      s('system-card', 'Your lead nurturing systems', 'Each card shows the stage, how far along it is and what is needed next.'),
      s('continue-row', 'Pick up where you left off', 'Go straight back to the exact step you were on.')
    ],
    'approvals': [
      s('approvals-list', 'Approval queues', 'Use the tabs to see your decisions, requests sent to others and completed approvals.')
    ],
    'workspace': [
      s('members', 'Access comes from SSO groups', 'Roles decide who can create, review and approve in this workspace.')
    ],

    /* new lead nurturing system */
    'new-system.start': [
      s('start-checklist', 'Add what you have', 'Upload or describe each item in a sentence. Nothing here blocks you; anything else can be added later.')
    ],
    'new-system.people': [
      s('approvers', 'Who approves each step', 'Filled in from your workspace. Change them only if this system needs different people.')
    ],
    'new-system.repository': [
      s('repo-card', 'Connect the repository', 'AIAE keeps the code here on its own branch. Next, it reads your documents.')
    ],

    /* system home */
    'system.overview': [
      s('next-step', 'Your next step', 'One clear action, based on where this system is. It also says whether AIAE can do it or a person must decide.'),
      s('lifecycle-rail', 'The lifecycle', 'Every stage with its progress. Locked stages say what unlocks them; the playbook splits AIAE work from person-owned decisions.'),
      s('explorer', 'Files', 'Your inputs, what AIAE created and every conversation.'),
      s('ask-aiae', 'Ask AIAE', 'Questions about this stage, answered from your documents. AIAE never approves anything.')
    ],
    /* Azure Boards: shown once, the first time someone opens each view on their own (the tour introduces it too) */
    'boards.board': [
      s('boards-board', 'Your tickets', 'Each card is something a person has to do. AIAE adds it when a stage opens and moves it as approvals are given. Drag a card to change its state.'),
      s('boards-rail', 'Azure Boards', 'Open it from here any time. The number is how many tickets still need someone.')
    ],
    'boards.work-items': [
      s('boards-list', 'Work items', 'The same tickets as a list. Open one to see what to do, where to do it and its Azure DevOps link.')
    ],
    'system.settings': [
      s('repo-settings', 'Repository settings', 'Changes that would reset approvals show exactly which ones first.')
    ],

    /* context */
    'context.analysis': [
      s('context-package', 'Review one complete document', 'Use the contents to move through every section. The package keeps sources, decisions and open questions together.'),
      s('context-gate', 'Review and approve here', 'Mark the complete package reviewed, then the Data Owner approves it on this screen.')
    ],
    'context.conversation': [
      s('question-card', 'One question at a time', 'Pick a quick reply, type your own answer or skip. Skipped questions become open items.'),
      s('context-panel', 'Context so far', 'Fills in as you answer, with where each fact came from.'),
      s('explorer', 'Your files', 'Open Files to see your inputs and what AIAE has drafted.')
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
    'design.architecture': [
      s('arch-tabs', 'Choose a view', 'Each tab says what it shows. Start with the lead journey.'),
      s('arch-canvas', 'Click any part', 'See what it does and which requirements it meets.')
    ],
    'design.prototype': [
      s('prototype-versions', 'Versions', 'Each change you ask for becomes a new version.'),
      s('prototype-chat', 'Ask for a change', 'Describe it in plain words. AIAE plans it and builds the next version.'),
      s('open-prototype', 'Open in a new tab', 'Try the prototype as a customer, an advisor or a campaign manager.'),
      s('design-gate', 'Review and approve here', 'Mark the selected version reviewed, check coverage and approve without leaving the prototype screen.')
    ],

    /* plan */
    'plan.plan': [
      s('requirement-plan', 'Open a requirement', 'See its tasks, dependencies, owner and estimate.')
    ],
    'plan.tests': [
      s('scenarios', 'Scenarios and cases', 'Each requirement has scenarios with Positive, Negative, Boundary, Failure, Consent, Permission and Recovery cases.')
    ],

    /* build */
    'build.build': [
      s('task-timeline', 'Built step by step', 'The build follows the lead flow. Nothing is released until you review the changes.')
    ],
    'build.changes': [
      s('change-cards', 'Summary first', 'What changed, by flow step. The code is in the next tab.')
    ],

    /* test */
    'test.running': [
      s('scenario-progress', 'Scenarios and cases', 'Each requirement keeps its scenario IDs, case IDs, steps, expected result, actual result and current status together.')
    ],
    'test.evidence': [
      s('evidence-toc', 'The evidence report', 'Everything approvers need, for the exact version tested.')
    ],

    /* user testing, hand-over, monitoring, change */
    'uat.testing': [
      s('test-app', 'MetLife runs SIT and UAT', 'AIAE hands over the candidate and cases. MetLife tests in its own environments.'),
      s('uat-results', 'Record an applicable POC correction', 'MetLife links the failed case, requirement, exact commit, environment, expected and actual results, evidence, severity and owner. AIAE then reviews the correction request.')
    ],
    'go-live.readiness': [
      s('handover-package', 'The release documents', 'Open or upload each document and mark it reviewed. Then the Deployment Owner and the QA and UAT lead accept the handover on this screen.')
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
