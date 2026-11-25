/* AIAE Lead Nurturing — data/glossary.js. Owner: package A1.
 * Plain-language glossary (domain glossaryPlainLanguage, reworded to the messaging rules). Shown from Help → Glossary. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  function g(term, plain, group) { return { id: term.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''), term: term, plain: plain, group: group }; }

  AIAE.defineGlossary([
    g('AIAE', 'AI-first Adaptive Engineering. MetLife’s workspace for creating, changing and monitoring lead management systems. AI agents do the groundwork; named people approve key delivery gates.', 'Basics'),
    g('Lead Management System', 'An application that captures interested customers, checks they agreed to be contacted, follows up with helpful messages and passes ready ones to an advisor.', 'Basics'),
    g('Lead', 'A person who has shown interest, for example by signing up for a newsletter or asking for a consultation.', 'Basics'),
    g('Workspace', 'A department’s area that groups its systems, documents and people within one region.', 'Basics'),
    g('Region / instance', 'Japan or India. Each has its own separate copy of AIAE, so data, rules and approvals never cross.', 'Basics'),
    g('POC / Pilot', 'POC: a proof that it works (Japan, no live customers). Pilot: a first real trial (India, after approval).', 'Basics'),
    g('SSO', 'Signing in with your MetLife company account.', 'Basics'),
    g('Sample data', 'Made-up records used for building, testing and this demo. Nothing connects to MetLife systems or customers.', 'Basics'),
    g('Version', 'A numbered state of your system, such as Version 1. Approvals always apply to one version.', 'Basics'),

    g('Consent', 'The customer’s permission to be contacted on a specific channel, such as email or SMS.', 'Lead Management System'),
    g('Opt-out / do-not-contact', 'The customer has said stop, or is on a list of people who must not be contacted.', 'Lead Management System'),
    g('Contact window (quiet hours)', 'The hours when contacting customers is allowed.', 'Lead Management System'),
    g('Journey', 'The path a type of lead follows, for example young professional, life event or dormant revival.', 'Lead Management System'),
    g('Segment', 'A group of leads that get the same messages and follow-ups.', 'Lead Management System'),
    g('Priority score (rule-based)', 'A number showing how ready a lead is to talk to an advisor, worked out from agreed rules. Above the agreed threshold, the lead is handed off.', 'Lead Management System'),
    g('Handoff', 'Passing a ready lead, with their history, to sales or an advisor.', 'Lead Management System'),
    g('Dormant revival', 'Trying again with leads who have gone quiet for a long time.', 'Lead Management System'),
    g('Web-to-call', 'A lead who asks online to be called back.', 'Lead Management System'),
    g('Baseline', 'The results before a change, used for comparison.', 'Lead Management System'),

    g('Context package', 'The approved documents and data that describe what to build.', 'Building a system'),
    g('System memory', 'What AIAE remembers about your system: conversations, approved requirements and progress so far.', 'Building a system'),
    g('Requirement', 'A rule the system must follow, written so someone can check it works.', 'Building a system'),
    g('Data source', 'A system or file that holds lead information, for example a web form, Adobe Campaign or Salesforce.', 'Building a system'),
    g('Data mapping', 'Which field in each source feeds which field in the new system, and how it is converted.', 'Building a system'),
    g('Prototype', 'Clickable sample screens to try before anything is built.', 'Building a system'),
    g('Architecture', 'A diagram of the system’s parts and how they talk to each other.', 'Building a system'),
    g('Build plan', 'The ordered list of work, risks and tests, approved before any code is written.', 'Building a system'),
    g('Test scenario', 'A situation to try, with the result we expect.', 'Building a system'),
    g('Test sandbox', 'A safe, separate copy where the system is built and tested with sample data.', 'Building a system'),
    g('User testing (UAT)', 'Business users try the tested version and confirm it works as agreed.', 'Building a system'),
    g('Evidence report', 'Saved test results linked to the exact version tested.', 'Building a system'),
    g('Feature branch', 'A separate copy of the code where AIAE makes changes before they are reviewed and merged.', 'Building a system'),
    g('PR and CI checks', 'Automatic checks on every task: secret and dependency scans, tests, build, SonarQube and Veracode. A task that passes merges into development by itself; one that fails goes back to its own branch.', 'Building a system'),
    g('Release record', 'The record linking a release to its code, tests and approvals.', 'Building a system'),

    g('Approval', 'A step where a named person must approve before work continues. AI agents never approve their own work.', 'Decisions'),
    g('Request changes', 'The approver asks AIAE to revise something. AIAE prepares a revised draft to check.', 'Decisions'),
    g('Needs redo', 'An earlier step changed, so a later approval no longer applies and must be checked again.', 'Decisions'),
    g('Guardrail', 'An automatic safety check that every agent must pass.', 'Decisions'),
    g('SAD', 'Solution Architecture Document: the versioned design (system, infrastructure and AI architecture, access register) that goes to the ARB walkthrough.', 'Governance'),
    g('ARB', 'Architecture Review Board. It approves the versioned SAD, with conditions, before onboarding or new provisioning depends on it. AIAE records the approval ID, conditions, scope and approver.', 'Governance'),
    g('EAI / DPC', 'MetLife registration decisions the system owner records for the system, as applicable.', 'Governance'),
    g('RUBI, RUAI / PRA', 'MetLife risk and assessment decisions the system owner records as applicable. A proof of concept can be marked not applicable with the reason.', 'Governance'),
    g('Access register', 'A list of every tool and service access the system needs, by owner and the stage that first uses it. A ticket or setup claim is not a verified grant.', 'Governance'),
    g('Verified grant', 'An access that was approved and then checked: who it is for, what it allows and when it expires.', 'Governance'),
    g('MetIQ consumer', 'A separate MetIQ connection for one system, with its own certificate and Key Vault credential. Allow at least seven days to onboard it.', 'Governance'),
    g('Deployed preview', 'A container build of the approved prototype on approved dev capacity, reviewed by the Business Owner before any code is written.', 'Governance'),

    g('Monitoring', 'Checking how the system runs and how leads move once it is in use.', 'Monitoring and change'),
    g('Suggestion', 'An improvement AIAE proposes from monitoring, with its evidence. Nothing changes until the Business Owner approves.', 'Monitoring and change'),
    g('Improvement backlog', 'Suggestions from monitoring waiting for the Business Owner’s decision.', 'Monitoring and change'),
    g('Inconclusive', 'There is not enough evidence to say whether a change helped.', 'Monitoring and change'),
    g('Change', 'A controlled update to a system in use. The current version keeps running while AIAE builds and tests the next one.', 'Monitoring and change'),

    g('Agent', 'An AI helper that does one job, such as asking discovery questions or writing tests.', 'AI'),
    g('MetIQ', 'MetLife’s gateway to approved AI models.', 'AI'),
    g('PMLI', 'PNB MetLife India Insurance Company Limited.', 'India')
  ]);
})();
