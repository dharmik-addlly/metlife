/* AIAE Lead Nurturing — data/admin.js. Owner: package B7.
 * Sample conversations between named people and AIAE, for the administrator's read-only Conversations page.
 * Chat in the prototype is stored per system and stage, so the people who are not the signed-in demo user
 * have their sample conversations here. Each message says how many minutes ago it was sent ('ago'), so the
 * times stay believable whenever the demo is opened. Live chats from sys.threads are merged in by pages/admin.js.
 * Conversation = { id, sys, stage, person, task?, messages: [{ role: 'user' | 'aiae', text, ago }] }.
 * AIAE never approves in chat: every answer here points to the approval page instead. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var SYS = 'in-lead-nurturing';

  function m(role, ago, text) { return { role: role, ago: ago, text: text }; }

  var CONVERSATIONS = [
    {
      id: 'cv-vikram-golive', sys: SYS, stage: 'golive', person: 'p-vikram', task: 'Release the pilot to India',
      messages: [
        m('user', 190, 'I am the Deployment Owner for the India pilot. What do I need to check before I approve go live?'),
        m('aiae', 189, 'Three things. The test evidence report is approved on the same version, both user testing sign-offs (technical and business) are recorded, and the handover package is complete. I cannot approve for you: the Go live approval is on the Handover page.'),
        m('user', 186, 'If the pilot misbehaves in the first week, can we roll back?'),
        m('aiae', 185, 'Yes. The roll-back plan in the handover package returns the pilot to the tested sandbox version. The Operations Owner, Ananya Das, confirms it, and the roll-back itself is also a person’s decision.'),
        m('user', 181, 'Which leads are in the pilot?'),
        m('aiae', 180, 'Only the group listed in the handover package: new web and campaign leads during the pilot period. Existing leads stay on the current process until a later release.')
      ]
    },
    {
      id: 'cv-rohan-test', sys: SYS, stage: 'test', person: 'p-rohan', task: 'Run the 9 approved scenarios in the sandbox',
      messages: [
        m('user', 410, 'One scenario about the do-not-contact list is marked as needing attention. What failed?'),
        m('aiae', 409, 'The lead had consent for email but was on the do-not-contact list for SMS. The message was held, as the approved requirement says, but the decision log did not record the reason. I have listed it as an issue on the Test page with the rule it relates to.'),
        m('user', 405, 'Is that a code problem or a test problem?'),
        m('aiae', 404, 'A code problem: the block works, but the record is missing. Review the fix on the Test page. After the fix, the scenarios run again on the new version, and the evidence report is rebuilt.')
      ]
    },
    {
      id: 'cv-kavya-uat', sys: SYS, stage: 'uat', person: 'p-kavya', task: 'User testing sign-off, technical and business',
      messages: [
        m('user', 640, 'What exactly am I signing off as the Business UAT approver?'),
        m('aiae', 639, 'That the system behaves the way the business agreed: the right leads get the right messages, at the right times, and ready leads reach sales with a complete record. Technical checks are signed off separately by Rohan Gupta.'),
        m('user', 636, 'Can I sign off if I only tried the sales handoff screens?'),
        m('aiae', 635, 'The sign-off panel lists every scenario for your role. Each one needs a decision (accepted or an issue) before the sign-off button opens, so nothing is left unchecked.')
      ]
    },
    {
      id: 'cv-priya-req', sys: SYS, stage: 'requirements', person: 'p-priya',
      messages: [
        m('user', 2950, 'Why are messages limited to 09:00–21:00 IST?'),
        m('aiae', 2949, 'That window comes from the outreach guidelines in the documents you shared. Messages that would fall outside it wait until 09:00 IST. You can ask for a different window, but a change to outreach rules needs the Compliance approver.'),
        m('user', 2944, 'Can we allow five follow-ups instead of three?'),
        m('aiae', 2943, 'I can raise it as a change request. It is a policy change, so Sanjay Kulkarni (Compliance) has to approve it. I have not changed anything.')
      ]
    },
    {
      id: 'cv-arjun-data', sys: SYS, stage: 'data', person: 'p-arjun',
      messages: [
        m('user', 3300, 'Leads come with phone numbers in different formats. How will they be matched?'),
        m('aiae', 3299, 'The data design maps every number to one standard format (phone_e164) before matching, and falls back to email when the phone is missing. Conflicting records are listed on the mapping screen for you to decide.'),
        m('user', 3295, 'What about leads that have neither?'),
        m('aiae', 3294, 'They cannot be matched safely, so they are held for review and never contacted. The count appears on the protection checks.')
      ]
    },
    {
      id: 'cv-neha-design', sys: SYS, stage: 'design', person: 'p-neha',
      messages: [
        m('user', 2400, 'Does the architecture keep consent checks in one place?'),
        m('aiae', 2399, 'Yes. Every send path goes through a single consent gate, so a message cannot leave without it. You can see it as the Consent check part in the architecture view.')
      ]
    },
    {
      id: 'cv-ananya-monitor', sys: SYS, stage: 'monitor', person: 'p-ananya',
      messages: [
        m('user', 95, 'What is suggestion REC-01 about?'),
        m('aiae', 94, 'Monitoring suggests handing consultation-page visitors to advisors at a score of 70 instead of 80. It is based on a small sample, so I recommend validating it in the pilot first. It is a suggestion only: the Business Owner decides.'),
        m('user', 90, 'Will this change anything in the live pilot?'),
        m('aiae', 89, 'No. Nothing changes until a person approves a new version, and it goes through the same tests and approvals as the first release.')
      ]
    },
    {
      id: 'cv-sanjay-build', sys: SYS, stage: 'build', person: 'p-sanjay', task: 'Keep reviewer version · record why it stays',
      messages: [
        m('user', 1500, 'A reviewer kept their own version of the consent check. Is that on record?'),
        m('aiae', 1499, 'Yes. The reason they gave and who decided are saved with the code review, and the build cannot be approved while an approved rule is unmet and no compliance override is recorded.')
      ]
    }
  ];

  AIAE.adminConversations = CONVERSATIONS;
})();
