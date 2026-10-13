/**
 * TEMPORARY mock data.
 *
 * Every surface that shows workspace data reads from this file: the app bar
 * (region chip, system switcher, search), the sidebar (recent systems) and
 * Systems.jsx (totals, filters and the system cards). There is no other copy of
 * this data in the app.
 *
 * To integrate the real API: delete this file, swap each import for your query
 * or fetch layer, and return the same shape. Nothing else has to change.
 *
 * Tip: set `systems` to `[]` to preview the first-run workspace — the app bar
 * withholds the region chip, system switcher and search, the sidebar drops the
 * recent list, and the registry section empties out.
 */

export const workspace = {
  productName: "AIAE Lead Nurturing",
  regionCode: "IN",
  regionName: "India",
  workspaceName: "Lead Nurturing",
  systemLabel: "All systems",
};

export const systems = [
  {
    id: "sys-001",
    name: "India Lead Nurturing System",
    release: "Sample release",
    summary:
      "One system for PNB MetLife India digital leads: captures and de-duplicates web and campaign leads, checks consent per channel and routes qualified enquiries to an advisor.",
    health: "Healthy",
    stage: "Pilot",
    contextPercent: 0,
    owner: "Advisory",
    journeys: ["J1 Intake", "J2 Nurture", "J3 Revival"],
    channels: ["Email", "WhatsApp", "Web"],
    pendingApprovals: 0,
    handoffs: 188,
    handoffWindow: "30 days",
    trend: [9, 14, 11, 18, 15, 23, 20, 27, 24, 32, 29, 38],
    note: "Sample state",
  },
];

/** Stages that count as live, for the "In use" tile. */
const liveStages = ["Pilot", "Live"];

/**
 * The four headline tiles, derived from the list so the numbers can never
 * drift from the systems shown underneath them.
 */
export function summaryStats(items = systems) {
  return [
    {
      label: "In progress",
      value: items.filter((s) => !liveStages.includes(s.stage)).length,
      foot: "Being designed, built or tested",
    },
    {
      label: "In use",
      value: items.filter((s) => liveStages.includes(s.stage)).length,
      foot: "Pilot",
    },
    {
      label: "Waiting for you",
      value: items.reduce((n, s) => n + s.pendingApprovals, 0),
      foot: "Nothing to approve",
    },
    {
      label: `Advisor handoffs · last 30 days`,
      value: items.reduce((n, s) => n + s.handoffs, 0).toLocaleString("en-IN"),
      foot: "Systems in use, sample traffic",
    },
  ];
}

/** The signed-in person, shown in the app bar account menu. */
export const currentUser = {
  initials: "PS",
  name: "Priya Sharma",
  role: "Business Owner · India · Lead Nurturing",
  department: "Head of Digital Marketing, PNB MetLife India",
};

/** Account menu entries, in display order. */
export const accountMenuItems = [
  { id: "workspace-settings", label: "Workspace settings", icon: "settings" },
  { id: "approvals", label: "Approvals", icon: "approvals" },
  { id: "sign-out", label: "Sign out", icon: "sign-out" },
];

/* ---------------------------------------------------------------- help panels
   Copy for the three help panels. Content, not API payload — kept here so the
   app bar carries no prose and this stays the one place to edit wording. */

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
export const glossarySections = [
  {
    title: "Basics",
    terms: [
      [
        "AIAE",
        "AI-first Adaptive Engineering. MetLife\u2019s workspace for creating, changing and monitoring lead nurturing systems. AI agents do the groundwork; named people approve key delivery gates.",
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
        "POC / Pilot",
        "POC: a proof that it works (Japan, no live customers). Pilot: a first real trial (India, after approval).",
      ],
      ["SSO", "Signing in with your MetLife company account."],
      [
        "Sample data",
        "Made-up records used for building, testing and this demo. Nothing connects to MetLife systems or customers.",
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
        "Opt-out / do-not-contact",
        "The customer has said stop, or is on a list of people who must not be contacted.",
      ],
      [
        "Contact window (quiet hours)",
        "The hours when contacting customers is allowed.",
      ],
      [
        "Journey",
        "The path a type of lead follows, for example young professional, life event or dormant revival.",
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
        "Dormant revival",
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
      [
        "Prototype",
        "Clickable sample screens to try before anything is built.",
      ],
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
        "Test sandbox",
        "A safe, separate copy where the system is built and tested with sample data.",
      ],
      [
        "User testing (UAT)",
        "Business users try the tested version and confirm it works as agreed.",
      ],
      [
        "Evidence report",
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
    title: "India",
    terms: [["PMLI", "PNB MetLife India Insurance Company Limited."]],
  },
];

/** "Keyboard shortcuts". `keys` renders as separate chips, "+" and "or" as text. */
export const keyboardShortcuts = [
  { label: "Search", keys: ["Ctrl", "+", "K", "or", "/"] },
  { label: "Close a menu, drawer or dialog", keys: ["Esc"] },
  { label: "Show keyboard shortcuts", keys: ["?"] },
  {
    label: "Demo tour: show or hide the panel",
    keys: ["Alt", "+", "Shift", "+", "T"],
  },
  { label: "Demo tour: next step", keys: ["Page Down", "or", "\u2192"] },
  { label: "Demo tour: previous step", keys: ["Page Up", "or", "\u2190"] },
  { label: "Demo tour: back to the first step", keys: ["Home"] },
  {
    label: "Demo tour: reset the demo data",
    keys: ["Alt", "+", "Shift", "+", "R"],
  },
];

export const shortcutsNote =
  "Demo tour keys work while the tour panel is open and you are not typing in a field.";

/** Filter options for the registry toolbar. */
export const systemFilters = [
  {
    label: "All stages",
    options: ["All stages", "In progress", "Pilot", "Live"],
  },
  {
    label: "All journeys",
    options: [
      "All journeys",
      "J1 Intake",
      "J2 Nurture",
      "J3 Revival",
      "J4 Escalation",
    ],
  },
  {
    label: "All channels",
    options: ["All channels", "Email", "WhatsApp", "Web"],
  },
  {
    label: "All owners",
    options: ["All owners", "Advisory", "Distribution", "Marketing"],
  },
];

/* ---------------------------------------------------------------------------
   Workspace settings. Each export can be emptied to preview that tab's
   first-run state — every surface below falls back to an empty state.
   --------------------------------------------------------------------------- */

/** Everyone in the India directory who may be granted access, whether or not
    they are in the workspace yet. "Add person" picks from here. */
export const directoryUsers = [
  {
    id: "dir-001",
    initials: "PS",
    name: "Priya Sharma",
    title: "Head of Digital Marketing",
  },
  {
    id: "dir-002",
    initials: "AM",
    name: "Arjun Mehta",
    title: "Customer Data Lead",
  },
  {
    id: "dir-003",
    initials: "NI",
    name: "Neha Iyer",
    title: "Solution Architect",
  },
  {
    id: "dir-004",
    initials: "RG",
    name: "Rohan Gupta",
    title: "QA and Security Lead",
  },
  {
    id: "dir-005",
    initials: "KR",
    name: "Kavya Reddy",
    title: "Campaign Manager",
  },
  {
    id: "dir-006",
    initials: "VS",
    name: "Vikram Singh",
    title: "Release Manager",
  },
  {
    id: "dir-007",
    initials: "AD",
    name: "Ananya Das",
    title: "Platform Operations Lead",
  },
  {
    id: "dir-008",
    initials: "SK",
    name: "Sanjay Kulkarni",
    title: "Compliance Officer",
  },
  {
    id: "dir-009",
    initials: "MJ",
    name: "Meera Joshi",
    title: "CRM Platform Lead",
  },
  {
    id: "dir-010",
    initials: "RT",
    name: "Rahul Thakur",
    title: "Data Protection Analyst",
  },
  { id: "dir-011", initials: "AN", name: "Aditi Nair", title: "Brand Manager" },
  {
    id: "dir-012",
    initials: "SP",
    name: "Suresh Pillai",
    title: "Accessibility Lead",
  },
  {
    id: "dir-013",
    initials: "NB",
    name: "Nisha Bhandari",
    title: "Legal Counsel",
  },
  {
    id: "dir-014",
    initials: "IK",
    name: "Imtiaz Khan",
    title: "Vendor Manager",
  },
  {
    id: "dir-015",
    initials: "DR",
    name: "Deepak Rao",
    title: "Product Manager",
  },
  {
    id: "dir-016",
    initials: "PM",
    name: "Pooja Menon",
    title: "Change Manager",
  },
  {
    id: "dir-017",
    initials: "RP",
    name: "Rajesh Pillai",
    title: "Training Lead",
  },
  { id: "dir-018", initials: "AV", name: "Anjali Verma", title: "UX Designer" },
  {
    id: "dir-019",
    initials: "SG",
    name: "Sameer Gupta",
    title: "Backend Engineer",
  },
  { id: "dir-020", initials: "KP", name: "Kiran Patel", title: "QA Engineer" },
  {
    id: "dir-021",
    initials: "RC",
    name: "Riya Chatterjee",
    title: "Data Engineer",
  },
  {
    id: "dir-022",
    initials: "MA",
    name: "Manish Agarwal",
    title: "DevOps Engineer",
  },
  {
    id: "dir-023",
    initials: "SK",
    name: "Sneha Kulkarni",
    title: "Marketing Analyst",
  },
  {
    id: "dir-024",
    initials: "AD",
    name: "Arjun Desai",
    title: "Business Analyst",
  },
  { id: "dir-025", initials: "FA", name: "Farhan Ali", title: "Risk Analyst" },
  { id: "dir-026", initials: "DR", name: "Divya Rao", title: "Content Writer" },
  {
    id: "dir-027",
    initials: "NV",
    name: "Nikhil Verma",
    title: "Support Lead",
  },
  {
    id: "dir-028",
    initials: "PS",
    name: "Priyanka Sen",
    title: "Data Steward",
  },
  {
    id: "dir-029",
    initials: "RM",
    name: "Rohan Malhotra",
    title: "Solutions Consultant",
  },
  {
    id: "dir-030",
    initials: "TS",
    name: "Tanvi Shah",
    title: "Growth Analyst",
  },
];

/** Every role a person can hold in this workspace. */
export const workspaceRoles = [
  "Requester",
  "Viewer",
  "Business Owner",
  "Data Owner",
  "Design Reviewer",
  "Security Owner",
  "Code Reviewer",
  "Technical UAT Approver",
  "Business UAT Approver",
  "Deployment Owner",
  "Operations Owner",
  "Compliance",
  "Brand Reviewer",
  "Accessibility Reviewer",
  "Legal Reviewer",
  "Vendor Owner",
  "Product Owner",
  "Change Advisory",
  "Training Sign-off",
];

/** Microsoft Entra groups a person can be placed in. */
export const accessGroups = [
  "owners",
  "approvers",
  "User testing approvers",
  "Viewers",
  "Release",
  "Operations",
  "Compliance",
];

/** People with access to this workspace, and the access group each one joins. */
export const workspacePeople = [
  {
    id: "per-001",
    directoryId: "dir-001",
    initials: "PS",
    name: "Priya Sharma",
    title: "Head of Digital Marketing",
    personaNote: "Sample persona",
    roles: ["Requester", "Business Owner", "Design Reviewer", "Code Reviewer"],
    accessGroup: "owners",
    isCurrentUser: true,
  },
  {
    id: "per-002",
    directoryId: "dir-002",
    initials: "AM",
    name: "Arjun Mehta",
    title: "Customer Data Lead",
    personaNote: "Sample persona",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-003",
    directoryId: "dir-003",
    initials: "NI",
    name: "Neha Iyer",
    title: "Solution Architect",
    personaNote: "Sample persona",
    roles: ["Design Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-004",
    directoryId: "dir-004",
    initials: "RG",
    name: "Rohan Gupta",
    title: "QA and Security Lead",
    personaNote: "Sample persona",
    roles: ["Technical UAT Approver", "Security Owner"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-005",
    directoryId: "dir-005",
    initials: "KR",
    name: "Kavya Reddy",
    title: "Campaign Manager",
    personaNote: "Sample persona",
    roles: ["Business UAT Approver"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-006",
    directoryId: "dir-006",
    initials: "VS",
    name: "Vikram Singh",
    title: "Release Manager",
    personaNote: "Sample persona",
    roles: ["Deployment Owner"],
    accessGroup: "Release",
  },
  {
    id: "per-007",
    directoryId: "dir-007",
    initials: "AD",
    name: "Ananya Das",
    title: "Platform Operations Lead",
    personaNote: "Sample persona",
    roles: ["Operations Owner"],
    accessGroup: "Operations",
  },
  {
    id: "per-008",
    directoryId: "dir-008",
    initials: "SK",
    name: "Sanjay Kulkarni",
    title: "Compliance Officer",
    personaNote: "Sample persona",
    roles: ["Compliance"],
    accessGroup: "Compliance",
  },
  {
    id: "per-009",
    directoryId: "dir-009",
    initials: "MJ",
    name: "Meera Joshi",
    title: "CRM Platform Lead",
    personaNote: "Sample persona",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-010",
    directoryId: "dir-010",
    initials: "RT",
    name: "Rahul Thakur",
    title: "Data Protection Analyst",
    personaNote: "Sample persona",
    roles: ["Compliance"],
    accessGroup: "Compliance",
  },
  {
    id: "per-011",
    directoryId: "dir-011",
    initials: "AN",
    name: "Aditi Nair",
    title: "Brand Manager",
    personaNote: "Sample persona",
    roles: ["Brand Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-012",
    directoryId: "dir-012",
    initials: "SP",
    name: "Suresh Pillai",
    title: "Accessibility Lead",
    personaNote: "Sample persona",
    roles: ["Accessibility Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-013",
    directoryId: "dir-013",
    initials: "NB",
    name: "Nisha Bhandari",
    title: "Legal Counsel",
    personaNote: "Sample persona",
    roles: ["Legal Reviewer"],
    accessGroup: "Compliance",
  },
  {
    id: "per-014",
    directoryId: "dir-014",
    initials: "IK",
    name: "Imtiaz Khan",
    title: "Vendor Manager",
    personaNote: "Sample persona",
    roles: ["Vendor Owner"],
    accessGroup: "Operations",
  },
  {
    id: "per-015",
    directoryId: "dir-015",
    initials: "DR",
    name: "Deepak Rao",
    title: "Product Manager",
    personaNote: "Sample persona",
    roles: ["Product Owner"],
    accessGroup: "owners",
  },
  {
    id: "per-016",
    directoryId: "dir-016",
    initials: "PM",
    name: "Pooja Menon",
    title: "Change Manager",
    personaNote: "Sample persona",
    roles: ["Change Advisory"],
    accessGroup: "Release",
  },
  {
    id: "per-017",
    directoryId: "dir-017",
    initials: "RP",
    name: "Rajesh Pillai",
    title: "Training Lead",
    personaNote: "Sample persona",
    roles: ["Training Sign-off"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-018",
    directoryId: "dir-018",
    initials: "AV",
    name: "Anjali Verma",
    title: "UX Designer",
    personaNote: "Sample persona",
    roles: ["Design Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-019",
    directoryId: "dir-019",
    initials: "SG",
    name: "Sameer Gupta",
    title: "Backend Engineer",
    personaNote: "Sample persona",
    roles: ["Code Reviewer"],
    accessGroup: "owners",
  },
  {
    id: "per-020",
    directoryId: "dir-020",
    initials: "KP",
    name: "Kiran Patel",
    title: "QA Engineer",
    personaNote: "Sample persona",
    roles: ["Technical UAT Approver"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-021",
    directoryId: "dir-021",
    initials: "RC",
    name: "Riya Chatterjee",
    title: "Data Engineer",
    personaNote: "Sample persona",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-022",
    directoryId: "dir-022",
    initials: "MA",
    name: "Manish Agarwal",
    title: "DevOps Engineer",
    personaNote: "Sample persona",
    roles: ["Code Reviewer", "Deployment Owner"],
    accessGroup: "Release",
  },
  {
    id: "per-023",
    directoryId: "dir-023",
    initials: "SK",
    name: "Sneha Kulkarni",
    title: "Marketing Analyst",
    personaNote: "Sample persona",
    roles: ["Viewer"],
    accessGroup: "Viewers",
  },
  {
    id: "per-024",
    directoryId: "dir-024",
    initials: "AD",
    name: "Arjun Desai",
    title: "Business Analyst",
    personaNote: "Sample persona",
    roles: ["Viewer"],
    accessGroup: "Viewers",
  },
];

/** Default approvals a new lead nurturing system starts with. */
export const approverDecisions = [
  {
    id: "dec-001",
    decision: "Business Owner",
    scope: "Requirements, test release, monitoring suggestions",
    approverId: "per-001",
    substituteId: null,
  },
  {
    id: "dec-002",
    decision: "Data Owner",
    scope: "Contact package and data design",
    approverId: "per-002",
    substituteId: "per-001",
  },
  {
    id: "dec-003",
    decision: "Design Reviewer",
    scope: "Design and build plan",
    approverId: "per-003",
    substituteId: null,
  },
  {
    id: "dec-004",
    decision: "Security Owner",
    scope: "Security checks on designs and releases",
    approverId: "per-004",
    substituteId: null,
  },
  {
    id: "dec-005",
    decision: "Code Reviewer",
    scope: "Code changes",
    approverId: "per-001",
    substituteId: null,
  },
  {
    id: "dec-006",
    decision: "Technical UAT Approver",
    scope: "Test release and user testing sign-off",
    approverId: "per-004",
    substituteId: null,
  },
  {
    id: "dec-007",
    decision: "Business UAT Approver",
    scope: "User testing sign-off",
    approverId: "per-005",
    substituteId: null,
  },
  {
    id: "dec-008",
    decision: "Deployment Owner",
    scope: "Hand over / go live",
    approverId: "per-006",
    substituteId: "per-007",
  },
  {
    id: "dec-009",
    decision: "Operations Owner",
    scope: "Monitoring and roll-back",
    approverId: "per-007",
    substituteId: null,
  },
  {
    id: "dec-010",
    decision: "Compliance",
    scope: "Consent and outreach changes",
    approverId: "per-008",
    substituteId: null,
  },
  {
    id: "dec-011",
    decision: "Data Protection Officer",
    scope: "Personal data fields and retention",
    approverId: "per-010",
    substituteId: "per-008",
  },
  {
    id: "dec-012",
    decision: "Brand Reviewer",
    scope: "Templates and campaign messaging",
    approverId: "per-011",
    substituteId: null,
  },
  {
    id: "dec-013",
    decision: "Accessibility Reviewer",
    scope: "Screen and document accessibility",
    approverId: "per-012",
    substituteId: null,
  },
  {
    id: "dec-014",
    decision: "Legal Reviewer",
    scope: "Customer communications",
    approverId: "per-013",
    substituteId: "per-008",
  },
  {
    id: "dec-015",
    decision: "Vendor Owner",
    scope: "Third-party integrations",
    approverId: "per-014",
    substituteId: null,
  },
  {
    id: "dec-016",
    decision: "Product Owner",
    scope: "Feature scope and roadmap",
    approverId: "per-015",
    substituteId: "per-001",
  },
  {
    id: "dec-017",
    decision: "Change Advisory",
    scope: "Material changes to live journeys",
    approverId: "per-016",
    substituteId: "per-001",
  },
  {
    id: "dec-018",
    decision: "Training Sign-off",
    scope: "Advisor enablement material",
    approverId: "per-017",
    substituteId: null,
  },
];

/** Source control connection shared by every system in this workspace. */
export const repositoryConnection = {
  provider: "Azure Repos",
  organisation: "pnbmetlife-aiae",
  area: workspace.workspaceName,
  connectionNote: "Connected",
  note: "AIAE works on its own branch in each repository and proposes every change for code review. It never changes the main branch directly.",
  repositories: [
    {
      id: "repo-001",
      slug: "aiae-india-lead-nurturing-system",
      systemName: "India Lead Nurturing System",
    },
  ],
};

/** Fixed facts about this regional instance. The region itself cannot move. */
export const regionDetails = {
  instanceName: "India AIAE instance (PNB MetLife)",
  lockNote: "Region is fixed. Workspace details can be edited.",
  region: workspace.regionName,
  phase: "Pilot",
  phaseNote:
    "Pilot, Live use only after the pilot decision (11–12 Feb 2027) and release approval.",
  department: workspace.workspaceName,
  timeZone: "IST",
  channels: ["Email", "SMS", "WhatsApp"],
  summary: `Lead nurturing systems for PNB MetLife ${workspace.regionName}. Pilot.`,
};

/** Why this data never leaves the region, and the rules that enforce it. */
export const dataResidency = {
  blurb: `Lead data, documents, decisions and approvals for ${workspace.regionName} · ${workspace.workspaceName} stay in the India AIAE instance (PNB MetLife). Japan and India never share data, rules or approvers.`,
  references: [
    {
      id: "ref-001",
      title: "India data protection rules (PDDP Act 2023)",
      note: "Sample reference — confirm with Compliance",
    },
    {
      id: "ref-002",
      title: "India telemarketing preferences (TRAI TCCCPR / DND)",
      note: "Sample reference — confirm with Compliance",
    },
  ],
};

/** Programme dates. The pilot window is a decision, not a deployment. */
export const keyDates = [
  { id: "date-001", label: "India readiness review", value: "4 Jan 2027" },
  { id: "date-002", label: "India build", value: "4 Jan 2027 – 15 Jan 2027" },
  {
    id: "date-003",
    label: "Change cycle test",
    value: "18 Jan 2027 – 29 Jan 2027",
  },
  {
    id: "date-004",
    label: "Pilot decision (not a deployment date)",
    value: "11 Feb 2027 – 12 Feb 2027",
  },
];

/** Deliberately not built in this phase, so nobody asks for it mid-demo. */
export const outOfScope = [
  "WhatsApp chatbots",
  "Product recommendation",
  "AI role-play or open-ended assistants",
  "Voice bots or automated calls",
  "Reusing Japan content, data or rules",
];

/** The four document slots a new system starts with. Each starts empty. */
export const documentGroups = [
  { id: "requirements", title: "Requirements & notes", icon: "doc" },
  { id: "workflows", title: "Workflows & messages", icon: "flow" },
  { id: "data", title: "Data & rules", icon: "database" },
  { id: "other", title: "Other", icon: "folder" },
];

/**
 * What "Use samples" fills each group with.
 *
 * `preview` is what the read-only drawer shows. Uploaded files have none, and
 * the drawer says so rather than showing an empty page.
 */
export const documentSamples = {
  requirements: [
    {
      id: "doc-001",
      name: "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      type: "DOCX",
      size: "208 KB",
      sample: true,
      preview: {
        tags: ["Business requirements", "IN", "Sample data"],
        sections: [
          {
            title: "Purpose",
            body: "Build one lead nurturing system for PNB MetLife India digital leads. It should move more qualified leads to sales faster, within the contact rules. Pilot in the India AIAE instance; all times in IST.",
          },
          {
            title: "Workflows in scope",
            body: "The system holds seven workflows: young professional, life event, senior customer, dormant revival, active buyer, face-to-face consultation and web-to-call. Version 1 should cover the workflows with approved templates; the rest follow in later versions.",
          },
          {
            title: "Candidate lead sources",
            body: 'The brief proposes website landing pages, Google and Meta campaign forms, and the "Call me back" form. Confirm systems, owners and access in discovery.',
          },
          {
            title: "Proposed handoff",
            body: "The brief proposes a score threshold and Salesforce/cali-centre destinations. Confirm queue names, ownership, fields and service targets in discovery.",
          },
          {
            title: "Candidate success measures",
            body: "Survey completion, time from lead to first sales contact, performance against the proposed 30-minute call-back target, and unsubscribe rate per channel. Baselines and targets require discovery approval.",
          },
        ],
      },
    },
    {
      id: "doc-002",
      name: "IN_Discovery_Workshop_Notes_2026-09.docx",
      type: "DOCX",
      size: "48 KB",
      sample: true,
      preview: {
        tags: ["Discovery", "IN", "Sample data"],
        sections: [
          {
            title: "What we agreed",
            body: "Seven workflows confirmed for version 1. Salesforce is the system of record for handoff; the call centre stays on the existing queue until integration is proven.",
          },
          {
            title: "Open questions",
            body: "Ownership of the two dormant-revival journeys is unassigned, and the DND check still needs a Compliance answer before any campaign is built.",
          },
        ],
      },
    },
  ],
  workflows: [
    {
      id: "doc-003",
      name: "IN_Workflows_and_Segments_v3.xlsx",
      type: "XLSX",
      size: "94 KB",
      sample: true,
      preview: {
        tags: ["Workflows", "IN", "Sample data"],
        sections: [
          {
            title: "Young professional",
            body: "18–30, first income. Entry on a campaign form, three touches over 21 days, then handoff above a 62 score.",
          },
          {
            title: "Dormant revival",
            body: "No contact in 12 months. Re-permission first, then a two-touch sequence. Suppressed while DND is unresolved.",
          },
        ],
      },
    },
    {
      id: "doc-004",
      name: "IN_Approved_Templates_EN_HI.xlsx",
      type: "XLSX",
      size: "60 KB",
      sample: true,
      preview: {
        tags: ["Templates", "IN", "Sample data"],
        sections: [
          {
            title: "English",
            body: "24 approved templates across seven workflows. Every one carries the consent line and the unsubscribe footer.",
          },
          {
            title: "Hindi",
            body: "24 approved templates matching the English set. Translations are reviewed by Compliance before release.",
          },
        ],
      },
    },
  ],
  data: [
    {
      id: "doc-005",
      name: "IN_Consent_DND_Contact_Rules.pdf",
      type: "PDF",
      size: "320 KB",
      sample: true,
      preview: {
        tags: ["Compliance", "IN", "Sample data"],
        sections: [
          {
            title: "Consent rules",
            body: "Consent is captured per channel and stored with the source and timestamp. Marketing consent is never inferred from a service interaction.",
          },
          {
            title: "DND and TCCCPR",
            body: "Every send checks the national DND list and the workspace suppression list first. A check that fails stops the message, not the workflow.",
          },
          {
            title: "Retention",
            body: "Lead records are kept for 24 months after the last interaction, then removed. Consent records are kept for the period the regulator requires.",
          },
        ],
      },
    },
    {
      id: "doc-006",
      name: "IN_Lead_Intake_Fields.csv",
      type: "CSV",
      size: "4 KB",
      sample: true,
      preview: {
        tags: ["Data dictionary", "IN", "Sample data"],
        sections: [
          {
            title: "Fields",
            body: "42 columns: 11 identity, 9 consent, 8 campaign attribution, 7 qualification and 7 handoff fields. Six are optional.",
          },
        ],
      },
    },
  ],
  other: [],
};

/** What the upload control accepts, and the limit, shown under the groups. */
export const documentRules =
  "PDF, Word, Excel, PowerPoint, CSV or text · 20 MB per file";

/**
 * Who approves what on a new system. These start as the workspace defaults —
 * the wizard only changes the people who differ for this system.
 *
 * `advanced` roles are folded under a heading rather than shown up front.
 */
export const systemApproverRoles = [
  {
    id: "business-owner",
    role: "Business Owner",
    personId: "dir-001",
    hint: "Approves requirements, rules and expected results",
  },
  {
    id: "data-owner",
    role: "Data Owner",
    personId: "dir-002",
    hint: "Approves how your inputs and data are used",
  },
  {
    id: "design-reviewer-1",
    role: "Design Reviewer 1",
    personId: "dir-001",
    hint: "Review the design and the build plan",
  },
  {
    id: "design-reviewer-2",
    role: "Design Reviewer 2",
    personId: "dir-003",
    hint: "Review the design and the build plan",
  },
  {
    id: "security-owner",
    role: "Security Owner",
    personId: "dir-004",
    hint: "Checks security in the design",
    advanced: true,
  },
  {
    id: "code-reviewer",
    role: "Code Reviewer",
    personId: "dir-001",
    hint: "Reviews code changes",
    advanced: true,
  },
  {
    id: "technical-uat-approver",
    role: "Technical UAT Approver",
    personId: "dir-004",
    hint: "Signs off technical user testing",
    advanced: true,
  },
  {
    id: "business-uat-approver",
    role: "Business UAT Approver",
    personId: "dir-005",
    hint: "Signs off business user testing",
    advanced: true,
  },
  {
    id: "deployment-owner",
    role: "Deployment Owner",
    personId: "dir-006",
    hint: "Approves the hand-over or release",
    advanced: true,
  },
  {
    id: "operations-owner",
    role: "Operations Owner",
    personId: "dir-007",
    hint: "Runs the system after release",
    advanced: true,
  },
];

/** Shown under the approver list, so nobody thinks AIAE approves on its own. */
export const approverNote =
  "AIAE prepares evidence. Named people make and record every approval.";

/** Repository defaults for a new system, and what connecting it will trigger. */
export const newSystemRepository = {
  provider: "Azure Repos",
  connectAction: "Authorize with Azure DevOps",
  pendingNote: "You will be sent to Microsoft Entra to approve access.",
  organisation: "pnbmetlife-aiae",
  project: "Lead Nurturing",
  repositories: [
    "aiae-india-lead-nurturing-system",
    "aiae-india-lead-nurturing-shared",
    "aiae-reference-content",
  ],
  repositoryHint: "Dedicated repository for this system.",
  defaultBranch: "main",
  workingBranch: "aiae/india-lead-nurturing-system",
  branchNote:
    "Changes go through pull-request review, with no direct writes to main.",
  permissions: [
    "Read code",
    "Create branches under aiae/*",
    "Open pull requests for human review",
    "Read build and test results",
  ],
  whatHappensNext: [
    {
      id: "next-001",
      title: "Conversation",
      note: "Confirm the starting details and resolve questions.",
      first: true,
    },
    {
      id: "next-002",
      title: "Review document analysis",
      note: "Check extracted facts and their sources.",
    },
    {
      id: "next-003",
      title: "Review the context package",
      note: "The Data Owner reviews it before requirements begin.",
    },
  ],
};

/** Requirements the global search can find, grouped under their system. */
export const requirements = [
  {
    id: "req-01",
    code: "REQ-01",
    title: "Capture and de-duplicate leads (phone, email or WhatsApp)",
    systemId: "sys-001",
  },
  {
    id: "req-02",
    code: "REQ-02",
    title: "Respect per-channel consent, opt-out and do-not-contact rules",
    systemId: "sys-001",
  },
  {
    id: "req-03",
    code: "REQ-03",
    title: "Segment by journey (young professional / life event / senior)",
    systemId: "sys-001",
  },
  {
    id: "req-04",
    code: "REQ-04",
    title:
      "Contact window 09:00–21:00 IST (proposed) and at most two messages a week",
    systemId: "sys-001",
  },
  {
    id: "req-05",
    code: "REQ-05",
    title: "Priority handoff to sales at a score of 80",
    systemId: "sys-001",
  },
  {
    id: "req-06",
    code: "REQ-06",
    title: "Messages in the lead's preferred language (English or Hindi)",
    systemId: "sys-001",
  },
];

/** Said under every search result set, so the limit is never a surprise. */
export const searchScopeNote =
  "Search is limited to the region workspace assigned through your sign-in.";
