/** "Getting started" checklist. Each step names where in the app it is done. */
export const gettingStarted = {
  done: 6,
  total: 6,
  intro: "Each step links to where you do it.",
  steps: [
    ["Sign in with MetLife SSO", "Your MetLife account. No separate password."],
    [
      "Open your assigned region",
      "Fixed by this deployment and your Entra ID group.",
    ],
    [
      "Create your first lead nurturing system",
      "Pick a type, add what you have and connect the repository.",
    ],
    [
      "Check what AIAE understood from your documents",
      "Source-linked facts, conflicts and what is still missing.",
    ],
    [
      "Answer AIAE's questions",
      "One question at a time; skip anything you are unsure about.",
    ],
    [
      "Get your first approval",
      "A named person approves required gates in the decision bar.",
    ],
  ],
};

/** "Glossary", grouped exactly as the prototype groups it. */
export function glossaryFor(pathname) {
  const india = /^\/systems\/sys-001(?:\/|$)/.test(pathname);
  return [
    {
      title: "Basics",
      terms: [
        [
          "AIAE",
          "AI-first Agentic Engineering. MetLife\u2019s workspace for creating, changing and monitoring lead nurturing systems. AI agents do the groundwork and assigned reviewers approve key delivery stages.",
        ],
        [
          "Lead nurturing system",
          "An application that captures interested customers, checks they agreed to be contacted, follows up with helpful messages and passes ready ones to an advisor.",
        ],
        [
          "Lead",
          "A person who has shown interest, for example by signing up for a newsletter or asking for a consultation.",
        ],
        [
          "Workspace",
          "A department\u2019s area that groups its systems, documents and people within one region.",
        ],
        [
          "Region / instance",
          "Japan or India. Each has its own separate copy of AIAE, so data, rules and approvals never cross.",
        ],
        [
          "POC",
          "POC: a proof that it works on synthetic data in a development environment. MetLife leads SIT, QA and UAT on the candidate.",
        ],
        ["SSO", "Signing in with your MetLife company account."],
        [
          "Development data",
          "Non-production records used for building and testing. Nothing connects to MetLife systems or customers.",
        ],
        [
          "Version",
          "A numbered state of your system, such as Version 1. Approvals always apply to one version.",
        ],
      ],
    },
    {
      title: "Lead nurturing",
      terms: [
        [
          "Consent",
          "The customer\u2019s permission to be contacted on a specific channel, such as email or SMS.",
        ],
        [
          india ? "Opt-out / do-not-contact" : "Opt-out / opt-in withdrawal",
          "The customer has said stop, or is on a list of people who must not be contacted.",
        ],
        [
          "Contact window (quiet hours)",
          "The hours when contacting customers is allowed.",
        ],
        [
          "Journey",
          india ? "The path a type of lead follows, for example young professional, life event or dormant revival." : "The path a type of lead follows, for example newsletter subscriber, life event or seminar applicant.",
        ],
        [
          "Segment",
          "A group of leads that get the same messages and follow-ups.",
        ],
        [
          "Priority score (rule-based)",
          "A number showing how ready a lead is to talk to an advisor, worked out from agreed rules. Above the agreed threshold, the lead is handed off.",
        ],
        [
          "Handoff",
          "Passing a ready lead, with their history, to sales or an advisor.",
        ],
        [
          india ? "Dormant revival" : "Seminar applicant",
          "Trying again with leads who have gone quiet for a long time.",
        ],
        ["Web-to-call", "A lead who asks online to be called back."],
        ["Baseline", "The results before a change, used for comparison."],
      ],
    },
    {
      title: "Building a system",
      terms: [
        [
          "Context package",
          "The approved documents and data that describe what to build.",
        ],
        [
          "System memory",
          "What AIAE remembers about your system: conversations, approved requirements and progress so far.",
        ],
        [
          "Requirement",
          "A rule the system must follow, written so someone can check it works.",
        ],
        [
          "Data source",
          "A system or file that holds lead information, for example a web form, Adobe Campaign or Salesforce.",
        ],
        [
          "Data mapping",
          "Which field in each source feeds which field in the new system, and how it is converted.",
        ],
        ["Prototype", "Clickable screens to review before anything is built."],
        [
          "Architecture",
          "A diagram of the system\u2019s parts and how they talk to each other.",
        ],
        [
          "Build plan",
          "The ordered list of work, risks and tests, approved before any code is written.",
        ],
        ["Test scenario", "A situation to try, with the result we expect."],
        [
          "Development environment",
          "A safe, separate copy where the system is built and tested with non-production records.",
        ],
        [
          "User testing (UAT)",
          "Business users try the tested version and confirm it works as agreed.",
        ],
        [
          "Test report",
          "Saved test results linked to the exact version tested.",
        ],
        [
          "Feature branch",
          "A separate copy of the code where AIAE makes changes before they are reviewed and merged.",
        ],
        [
          "Code review",
          "A named reviewer checks and approves code changes before they join the main version.",
        ],
        [
          "Release record",
          "The record linking a release to its code, tests and approvals.",
        ],
      ],
    },
    {
      title: "Decisions",
      terms: [
        [
          "Approval",
          "A step where a named person must approve before work continues. AI agents never approve their own work.",
        ],
        [
          "Request changes",
          "The approver asks AIAE to revise something. AIAE prepares a revised draft to check.",
        ],
        [
          "Needs redo",
          "An earlier step changed, so a later approval no longer applies and must be checked again.",
        ],
        ["Guardrail", "An automatic safety check that every agent must pass."],
      ],
    },
    {
      title: "Monitoring and change",
      terms: [
        [
          "Monitoring",
          "Checking how the system runs and how leads move once it is in use.",
        ],
        [
          "Suggestion",
          "An improvement AIAE proposes from monitoring, with its evidence. Nothing changes until the Business Owner approves.",
        ],
        [
          "Improvement backlog",
          "Suggestions from monitoring waiting for the Business Owner\u2019s decision.",
        ],
        [
          "Inconclusive",
          "There is not enough evidence to say whether a change helped.",
        ],
        [
          "Change",
          "A controlled update to a system in use. The current version keeps running while AIAE builds and tests the next one.",
        ],
      ],
    },
    {
      title: "AI",
      terms: [
        [
          "Agent",
          "An AI helper that does one job, such as asking discovery questions or writing tests.",
        ],
        ["MetIQ", "MetLife\u2019s gateway to approved AI models."],
      ],
    },
    {
      title: india ? "India" : "Japan",
      terms: [india ? ["PMLI", "PNB MetLife India Insurance Company Limited."] : ["MetLife Japan", "MetLife Japan."]],
    },
  ];
}

/** "Keyboard shortcuts". `keys` renders as separate chips, "+" and "or" as text. */
export const keyboardShortcuts = [
  { label: "Search", keys: ["Ctrl", "+", "K", "or", "/"] },
  { label: "Close a menu, drawer or dialog", keys: ["Esc"] },
  { label: "Show keyboard shortcuts", keys: ["?"] },
  { label: "Move to the next field", keys: ["Tab"] },
];

export const shortcutsNote =
  "Shortcuts are ignored while you are typing in a field.";
