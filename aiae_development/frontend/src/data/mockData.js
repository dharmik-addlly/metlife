/**
 * Market-aware mock data façade.
 *
 * The India fixtures are embedded below in `india`; this single module keeps the
 * same named exports, but points them at the Japan dataset when the reader is
 * in the Japan project and at the original India dataset for sys-001. Japan is
 * the first project; India stays available as the second one.
 *
 * No UI is added here: the existing system switcher, cards and screens simply
 * receive data for the project they are showing.
 */

/** The connected application flowchart shown on Data flow in the prototype. */
export const applicationFlow = {
  eyebrow: "Complete application flow",
  title: "From sign-in to consultation and sign-out",
  intro: "Follow the arrows. Select any step for its inputs, actions and outcome.",
  start: "Start",
  end: {
    eyebrow: "End of session",
    title: "Session closed. Lead work preserved.",
    body: "Open leads and saved activity remain available at the next sign-in.",
  },
  legend: [
    { id: "terminal", label: "Start / end" },
    { id: "process", label: "Process" },
    { id: "decision", label: "Decision" },
    { id: "branch", label: "Alternative path" },
  ],
  // Explicit graph links; the backend can return the same contract.
  edges: [
    { from: "start", to: "login" },
    { from: "login", to: "session" },
    { from: "session", to: "dashboard", label: "Yes" },
    { from: "dashboard", to: "capture" },
    { from: "capture", to: "validation" },
    { from: "validation", to: "dedupe", label: "Yes" },
    { from: "dedupe", to: "consent" },
    { from: "consent", to: "routing", label: "Yes" },
    { from: "routing", to: "nurture" },
    { from: "nurture", to: "engagement" },
    { from: "engagement", to: "priority" },
    { from: "priority", to: "qualification" },
    { from: "qualification", to: "handoff", label: "Yes" },
    { from: "handoff", to: "outcome" },
    { from: "outcome", to: "reporting" },
    { from: "reporting", to: "signout" },
    { from: "login", to: "login-branch", kind: "alternative" },
    { from: "login-branch", to: "login", kind: "loop" },
    { from: "session", to: "session-branch", kind: "alternative", label: "No" },
    { from: "session-branch", to: "login", kind: "loop" },
    { from: "validation", to: "validation-branch", kind: "alternative", label: "No" },
    { from: "validation-branch", to: "validation", kind: "loop" },
    { from: "dedupe", to: "dedupe-branch", kind: "alternative" },
    { from: "dedupe-branch", to: "dedupe", kind: "loop" },
    { from: "consent", to: "consent-branch", kind: "alternative", label: "No" },
    { from: "consent-branch", to: "consent", kind: "loop" },
    { from: "nurture", to: "nurture-branch", kind: "alternative" },
    { from: "nurture-branch", to: "nurture", kind: "loop" },
    { from: "qualification", to: "qualification-branch", kind: "alternative", label: "No" },
    { from: "qualification-branch", to: "nurture", kind: "loop" },
    { from: "outcome", to: "outcome-branch", kind: "alternative" },
    { from: "outcome-branch", to: "outcome", kind: "loop" },
  ],
  phases: [
    {
      id: "intake",
      title: "Sign in & receive leads",
      summary: "Enter the application and bring lead registrations into the workspace.",
      steps: [
        {
          id: "login",
          title: "Sign in",
          caption: "Email address + password",
          icon: "lock",
          shape: "process",
          actor: "Application user",
          input: "A registered email address and password.",
          actions: [
            "Register and verify an email before the first sign-in.",
            "Enter credentials on the sign-in page.",
            "Validate the account without exposing which field was wrong.",
          ],
          output: "An authenticated session, or a sign-in error.",
          branch: { text: "Retry sign-in / access help", backTo: "login" },
        },
        {
          id: "session",
          title: "Access allowed?",
          caption: "Load session and permissions",
          icon: "shield",
          shape: "decision",
          actor: "Application",
          input: "Authenticated account, session and assigned permissions.",
          actions: [
            "Check that the session is valid and has not expired.",
            "Load the permitted workspace, screens and actions.",
            "Keep protected data unavailable to unauthorised users.",
          ],
          output: "A permitted workspace with access controls applied.",
          branch: { text: "Sign in again", backTo: "login" },
        },
        {
          id: "dashboard",
          title: "Open dashboard",
          caption: "See leads and follow-up work",
          icon: "grid",
          shape: "process",
          actor: "Application user",
          input: "Accessible lead records, activity and assigned follow-ups.",
          actions: [
            "Show the lead work queue and available summary measures.",
            "Let the user search, filter and open permitted records.",
            "Show the latest recorded status and next action.",
          ],
          output: "A selected lead or an intake action to work on.",
        },
        {
          id: "capture",
          title: "Receive lead data",
          caption: "Collect registrations and requests",
          icon: "database",
          shape: "process",
          actor: "Application / permitted intake process",
          input: "Lead registrations and consultation requests from the selected sources.",
          actions: [
            "Retain source reference, contact details, survey responses and consent.",
            "Record intake failures for correction instead of dropping a lead.",
          ],
          output: "Source-linked lead inputs ready for validation.",
        },
      ],
    },
    {
      id: "prepare",
      title: "Prepare each lead",
      summary: "Create a reliable lead profile and decide whether contact is allowed.",
      steps: [
        {
          id: "validation",
          title: "Data valid?",
          caption: "Check required fields and formats",
          icon: "check",
          shape: "decision",
          actor: "Application",
          input: "Received source records and the agreed field mapping.",
          actions: [
            "Check required identifiers, formats and allowed values.",
            "Normalise values only through the agreed mapping rules.",
            "Hold records that cannot be interpreted safely.",
          ],
          output: "Validated values, or a record waiting for correction.",
          branch: { text: "Correct missing data", backTo: "validation" },
        },
        {
          id: "dedupe",
          title: "Match duplicates",
          caption: "Build one linked lead profile",
          icon: "users",
          shape: "process",
          actor: "Application",
          input: "Validated identifiers and existing lead profiles.",
          actions: [
            "Compare agreed identity keys such as email or phone.",
            "Link duplicate registrations while preserving source history.",
            "Route ambiguous matches for review rather than merging.",
          ],
          output: "One lead profile with linked registrations.",
          branch: { text: "Review before merging", backTo: "dedupe" },
        },
        {
          id: "consent",
          title: "Contact allowed?",
          caption: "Confirm permission per channel",
          icon: "shield",
          shape: "decision",
          actor: "Application",
          input: "Recorded opt-in, withdrawals, contact preferences and applicable rules.",
          actions: [
            "Check permission before every outbound contact.",
            "Apply unsubscribe or do-not-contact instructions.",
            "Preserve consent history even when contact is blocked.",
          ],
          output: "Contact allowed for a permitted channel, or a contact hold.",
          branch: { text: "Contact on hold", backTo: "consent" },
        },
        {
          id: "routing",
          title: "Assign journey",
          caption: "Use profile and survey answers",
          icon: "route",
          shape: "process",
          actor: "Application",
          input: "Lead profile, survey responses and permitted contact channels.",
          actions: [
            "Apply the agreed journey rules to profile and survey data.",
            "Record the selected journey and rule version.",
            "Keep unclear routing inputs visible rather than inventing a preference.",
          ],
          output: "A lead journey with the applicable next action.",
        },
      ],
    },
    {
      id: "manage",
      title: "Manage & qualify leads",
      summary: "Follow up responsibly and identify the leads ready for a consultation.",
      steps: [
        {
          id: "nurture",
          title: "Manage follow-ups",
          caption: "Use permitted contact channels",
          icon: "chat",
          shape: "process",
          actor: "Application / approved messaging service",
          input: "Journey assignment, consent and approved content.",
          actions: [
            "Select approved content for the lead’s current journey.",
            "Apply the agreed contact window, frequency and limits.",
            "Recheck consent at send time and record delivery events.",
          ],
          output: "A recorded message attempt and its delivery status.",
          branch: { text: "Wait until allowed", backTo: "nurture" },
        },
        {
          id: "engagement",
          title: "Record engagement",
          caption: "Link permitted responses to a lead",
          icon: "activity",
          shape: "process",
          actor: "Application / permitted event source",
          input: "Available delivery events, opens, clicks and customer responses.",
          actions: [
            "Attach events only when a reliable identity link exists.",
            "Record survey changes, consultation requests and unsubscribe events.",
          ],
          output: "An updated lead activity history.",
        },
        {
          id: "priority",
          title: "Prioritise leads",
          caption: "Explain the next best action",
          icon: "target",
          shape: "process",
          actor: "Application",
          input: "Permitted engagement history and the agreed priority rules.",
          actions: [
            "Apply only the agreed scoring or priority rules.",
            "Preserve a supplied score where the contract requires it.",
            "Store the rule and supporting activity behind each decision.",
          ],
          output: "A lead priority with an explainable next action.",
        },
        {
          id: "qualification",
          title: "Consultation ready?",
          caption: "Check readiness or an explicit request",
          icon: "route",
          shape: "decision",
          actor: "Application / business rules",
          input: "Lead profile, consultation request and qualification criteria.",
          actions: [
            "Check for an explicit request or the agreed qualification trigger.",
            "Prepare eligible leads for advisor handoff.",
            "Keep other leads in the permitted follow-up journey.",
          ],
          output: "Advisor handoff, or continued permitted lead management.",
          branch: { text: "Continue follow-ups", backTo: "nurture" },
        },
      ],
    },
    {
      id: "complete",
      title: "Consult, report & sign out",
      summary: "Complete the handoff, review recorded outcomes and close the session.",
      steps: [
        {
          id: "handoff",
          title: "Hand off to advisor",
          caption: "Share the permitted consultation summary",
          icon: "handoff",
          shape: "process",
          actor: "Application / advisor",
          input: "Qualified lead, survey responses, contact details and relevant activity.",
          actions: [
            "Prepare the agreed consultation summary with its reason.",
            "Pass it to the configured advisor destination.",
            "Record handoff status and any delivery failure.",
          ],
          output: "A recorded consultation handoff or a visible retry action.",
        },
        {
          id: "outcome",
          title: "Advisor follow-up",
          caption: "Confirm consultation status and next action",
          icon: "user",
          shape: "process",
          actor: "Assigned advisor / permitted business user",
          input: "Handoff summary and the advisor’s consultation update.",
          actions: [
            "Review the lead and follow the agreed consultation process.",
            "Record or confirm the outcome through an approved return path.",
          ],
          output: "A recorded outcome where supported.",
          branch: { text: "Explicit update required", backTo: "outcome" },
        },
        {
          id: "reporting",
          title: "Review reports",
          caption: "Track activity and recorded results",
          icon: "chart",
          shape: "process",
          actor: "Permitted business user",
          input: "Recorded lead, contact, handoff and available outcome data.",
          actions: [
            "Review lead volumes, engagement and handoff measures.",
            "Calculate outcomes only from recorded evidence.",
            "Keep personal data limited to the user’s permissions.",
          ],
          output: "An evidence-based view of lead activity and business results.",
        },
        {
          id: "signout",
          title: "Sign out",
          caption: "Close the session securely",
          icon: "logout",
          shape: "terminal",
          actor: "Application user / application",
          input: "Active authenticated session.",
          actions: [
            "End the session and invalidate its access.",
            "Return to sign-in and protect previously opened routes.",
          ],
          output: "A closed session; saved lead work remains available.",
        },
      ],
    },
  ],
};

const india = (() => {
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

const workspace = {
  productName: "AIAE Lead Management",
  regionCode: "IN",
  regionName: "India",
  workspaceName: "Lead Nurturing",
  systemLabel: "All projects",
};

const systems = [
  {
    id: "sys-001",
    name: "India Lead Nurturing System",
    release: "Release 1.0",
    summary:
      "One system for PNB MetLife India digital leads: captures and de-duplicates web and campaign leads, checks consent per channel and routes qualified enquiries to an advisor.",
    health: "Healthy",
    stage: "POC",
    /** Which lifecycle module this system is in — the switcher shows it. */
    currentModule: "context",
    contextPercent: 0,
    /** Stands in for the system's inputs plus the documents AIAE has generated,
        which is what the header's Files button counts. */
    fileCount: 6,
    owner: "Advisory",
    journeys: ["J1 Intake", "J2 Nurture", "J3 Revival"],
    channels: ["Email", "WhatsApp", "Web"],
    pendingApprovals: 0,
    handoffs: 188,
    handoffWindow: "30 days",
    trend: [9, 14, 11, 18, 15, 23, 20, 27, 24, 32, 29, 38],
    note: "Synced 2 hours ago",
  },
];

/** Stages treated as live for the "In progress" tile. */
const liveStages = ["POC", "Live", "Monitoring"];

/**
 * The four headline tiles, derived from the list so the numbers can never
 * drift from the systems shown underneath them.
 */
function summaryStats(items = systems) {
  return [
    {
      label: "In progress",
      value: items.filter((s) => !liveStages.includes(s.stage)).length,
      foot: "Design, build and review",
    },
    {
      label: "With outcome data",
      value: items.filter((s) => Number.isFinite(s.handoffs) && s.trend?.length > 0).length,
      foot: "Sample data",
    },
    {
      label: "Waiting for you",
      value: items.reduce((n, s) => n + s.pendingApprovals, 0),
      foot: items.some((s) => s.pendingApprovals > 0) ? "Approvals pending" : "Nothing to approve",
    },
    {
      label: "Advisor handoffs",
      value: items.reduce((n, s) => n + s.handoffs, 0).toLocaleString("en-IN"),
      foot: "Sample data",
    },
  ];
}

/** The signed-in person, shown in the app bar account menu. */
const currentUser = {
  initials: "PS",
  name: "Priya Sharma",
  role: "Business Owner · India · Lead Nurturing",
  department: "Head of Digital Marketing, PNB MetLife India",
};

/* ---------------------------------------------------------------- help panels
   Copy for the three help panels. Content, not API payload — kept here so the
   app bar carries no prose and this stays the one place to edit wording. */

/** "Getting started" checklist. Each step names where in the app it is done. */
const gettingStarted = {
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
const glossarySections = [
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
    title: "India",
    terms: [["PMLI", "PNB MetLife India Insurance Company Limited."]],
  },
];

/** "Keyboard shortcuts". `keys` renders as separate chips, "+" and "or" as text. */
const keyboardShortcuts = [
  { label: "Search", keys: ["Ctrl", "+", "K", "or", "/"] },
  { label: "Close a menu, drawer or dialog", keys: ["Esc"] },
  { label: "Show keyboard shortcuts", keys: ["?"] },
  { label: "Move to the next field", keys: ["Tab"] },
];

const shortcutsNote =
  "Shortcuts are ignored while you are typing in a field.";

/** Filter options for the registry toolbar. */
const systemFilters = [
  {
    label: "All stages",
    options: ["All stages", "In progress", "POC", "Live"],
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
const directoryUsers = [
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
const workspaceRoles = [
  "Requester",
  "Viewer",
  "Business Owner",
  "Data Owner",
  "Design Reviewer",
  "Security Owner",
  "AIAE Technical Reviewer",
  "Technical Lead",
  "Repository Owner",
  "MetLife QA Lead",
  "MetLife IT / Platform Owner",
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
const accessGroups = [
  "owners",
  "approvers",
  "User testing approvers",
  "Viewers",
  "Release",
  "Operations",
  "Compliance",
];

/** People with access to this workspace, and the access group each one joins. */
const workspacePeople = [
  {
    id: "per-001",
    directoryId: "dir-001",
    initials: "PS",
    name: "Priya Sharma",
    title: "Head of Digital Marketing",
    roles: ["Requester", "Business Owner", "Design Reviewer", "AIAE Technical Reviewer"],
    accessGroup: "owners",
    isCurrentUser: true,
  },
  {
    id: "per-002",
    directoryId: "dir-002",
    initials: "AM",
    name: "Arjun Mehta",
    title: "Customer Data Lead",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-003",
    directoryId: "dir-003",
    initials: "NI",
    name: "Neha Iyer",
    title: "Solution Architect",
    roles: ["Design Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-004",
    directoryId: "dir-004",
    initials: "RG",
    name: "Rohan Gupta",
    title: "QA and Security Lead",
    roles: ["MetLife QA Lead", "Security Owner"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-005",
    directoryId: "dir-005",
    initials: "KR",
    name: "Kavya Reddy",
    title: "Campaign Manager",
    roles: ["Technical Lead"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-006",
    directoryId: "dir-006",
    initials: "VS",
    name: "Vikram Singh",
    title: "Release Manager",
    roles: ["MetLife IT / Platform Owner"],
    accessGroup: "Release",
  },
  {
    id: "per-007",
    directoryId: "dir-007",
    initials: "AD",
    name: "Ananya Das",
    title: "Platform Operations Lead",
    roles: ["Repository Owner"],
    accessGroup: "Operations",
  },
  {
    id: "per-008",
    directoryId: "dir-008",
    initials: "SK",
    name: "Sanjay Kulkarni",
    title: "Compliance Officer",
    roles: ["Compliance"],
    accessGroup: "Compliance",
  },
  {
    id: "per-009",
    directoryId: "dir-009",
    initials: "MJ",
    name: "Meera Joshi",
    title: "CRM Platform Lead",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-010",
    directoryId: "dir-010",
    initials: "RT",
    name: "Rahul Thakur",
    title: "Data Protection Analyst",
    roles: ["Compliance"],
    accessGroup: "Compliance",
  },
  {
    id: "per-011",
    directoryId: "dir-011",
    initials: "AN",
    name: "Aditi Nair",
    title: "Brand Manager",
    roles: ["Brand Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-012",
    directoryId: "dir-012",
    initials: "SP",
    name: "Suresh Pillai",
    title: "Accessibility Lead",
    roles: ["Accessibility Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-013",
    directoryId: "dir-013",
    initials: "NB",
    name: "Nisha Bhandari",
    title: "Legal Counsel",
    roles: ["Legal Reviewer"],
    accessGroup: "Compliance",
  },
  {
    id: "per-014",
    directoryId: "dir-014",
    initials: "IK",
    name: "Imtiaz Khan",
    title: "Vendor Manager",
    roles: ["Vendor Owner"],
    accessGroup: "Operations",
  },
  {
    id: "per-015",
    directoryId: "dir-015",
    initials: "DR",
    name: "Deepak Rao",
    title: "Product Manager",
    roles: ["Product Owner"],
    accessGroup: "owners",
  },
  {
    id: "per-016",
    directoryId: "dir-016",
    initials: "PM",
    name: "Pooja Menon",
    title: "Change Manager",
    roles: ["Change Advisory"],
    accessGroup: "Release",
  },
  {
    id: "per-017",
    directoryId: "dir-017",
    initials: "RP",
    name: "Rajesh Pillai",
    title: "Training Lead",
    roles: ["Training Sign-off"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-018",
    directoryId: "dir-018",
    initials: "AV",
    name: "Anjali Verma",
    title: "UX Designer",
    roles: ["Design Reviewer"],
    accessGroup: "approvers",
  },
  {
    id: "per-019",
    directoryId: "dir-019",
    initials: "SG",
    name: "Sameer Gupta",
    title: "Backend Engineer",
    roles: ["AIAE Technical Reviewer"],
    accessGroup: "owners",
  },
  {
    id: "per-020",
    directoryId: "dir-020",
    initials: "KP",
    name: "Kiran Patel",
    title: "QA Engineer",
    roles: ["MetLife QA Lead"],
    accessGroup: "User testing approvers",
  },
  {
    id: "per-021",
    directoryId: "dir-021",
    initials: "RC",
    name: "Riya Chatterjee",
    title: "Data Engineer",
    roles: ["Data Owner"],
    accessGroup: "approvers",
  },
  {
    id: "per-022",
    directoryId: "dir-022",
    initials: "MA",
    name: "Manish Agarwal",
    title: "DevOps Engineer",
    roles: ["AIAE Technical Reviewer", "MetLife IT / Platform Owner"],
    accessGroup: "Release",
  },
  {
    id: "per-023",
    directoryId: "dir-023",
    initials: "SK",
    name: "Sneha Kulkarni",
    title: "Marketing Analyst",
    roles: ["Viewer"],
    accessGroup: "Viewers",
  },
  {
    id: "per-024",
    directoryId: "dir-024",
    initials: "AD",
    name: "Arjun Desai",
    title: "Business Analyst",
    roles: ["Viewer"],
    accessGroup: "Viewers",
  },
];

/** Default approvals a new lead nurturing system starts with. */
const approverDecisions = [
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
    scope: "Security checks on the design and candidate",
    approverId: "per-004",
    substituteId: null,
  },
  {
    id: "dec-005",
    decision: "AIAE Technical Reviewer",
    scope: "Code changes",
    approverId: "per-001",
    substituteId: null,
  },
  {
    id: "dec-006",
    decision: "MetLife QA Lead",
    scope: "POC test specification",
    approverId: "per-004",
    substituteId: null,
  },
  {
    id: "dec-007",
    decision: "Technical Lead",
    scope: "BRD, build plan and repository baseline",
    approverId: "per-005",
    substituteId: null,
  },
  {
    id: "dec-008",
    decision: "MetLife IT / Platform Owner",
    scope: "Access, environment and platform tickets",
    approverId: "per-006",
    substituteId: "per-007",
  },
  {
    id: "dec-009",
    decision: "Repository Owner",
    scope: "Repository baseline and branch protection",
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
const repositoryConnection = {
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
const regionDetails = {
  instanceName: "India AIAE instance (PNB MetLife)",
  lockNote: "Region is fixed. Workspace details can be edited.",
  region: workspace.regionName,
  phase: "POC",
  phaseNote:
    "Proof of concept. MetLife leads SIT, QA and UAT and decides on any wider use.",
  department: workspace.workspaceName,
  timeZone: "IST",
  channels: ["Email", "SMS", "WhatsApp"],
  summary: `Lead nurturing systems for PNB MetLife ${workspace.regionName}. POC.`,
};

/** Why this data never leaves the region, and the rules that enforce it. */
const dataResidency = {
  blurb: `Lead data, documents, decisions and approvals for ${workspace.regionName} · ${workspace.workspaceName} stay in the India AIAE instance (PNB MetLife). Japan and India never share data, rules or approvers.`,
  references: [
    {
      id: "ref-001",
      title: "India data protection rules (PDDP Act 2023)",
      note: "Reference — confirm with Compliance",
    },
    {
      id: "ref-002",
      title: "India telemarketing preferences (TRAI TCCCPR / DND)",
      note: "Reference — confirm with Compliance",
    },
  ],
};

/** Programme dates. The POC window is a decision, not a deployment. */
const keyDates = [
  { id: "date-001", label: "India readiness review", value: "4 Jan 2027" },
  { id: "date-002", label: "India build", value: "4 Jan 2027 – 15 Jan 2027" },
  {
    id: "date-003",
    label: "Change cycle test",
    value: "18 Jan 2027 – 29 Jan 2027",
  },
  {
    id: "date-004",
    label: "POC decision point (not a deployment date)",
    value: "11 Feb 2027 – 12 Feb 2027",
  },
];

/** Deliberately not built in this phase, so nobody asks for it mid-build. */
const outOfScope = [
  "WhatsApp chatbots",
  "Product recommendation",
  "AI role-play or open-ended assistants",
  "Voice bots or automated calls",
  "Reusing Japan content, data or rules",
];

/** The four document slots a new system starts with. Each starts empty. */
const documentGroups = [
  { id: "requirements", title: "Requirements & notes", icon: "doc" },
  { id: "workflows", title: "Workflows & messages", icon: "flow" },
  { id: "data", title: "Data & rules", icon: "database" },
  { id: "other", title: "Other", icon: "folder" },
];

/**
 * The reference documents each group can be filled with.
 *
 * `preview` is what the read-only drawer shows. Uploaded files have none, and
 * the drawer says so rather than showing an empty page.
 */
const referenceDocuments = {
  requirements: [
    {
      id: "doc-001",
      name: "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      type: "DOCX",
      size: "208 KB",
      sourceType: "brd",
      summary:
        "This source was read to synthesize goals, contact windows, and workflow routing rules.",
      reference: true,
      preview: {
        tags: ["Business requirements", "IN", "Reference"],
        sections: [
          {
            title: "Purpose",
            body: "Build one lead nurturing system for PNB MetLife India digital leads. It should move more qualified leads to sales faster, within the contact rules. Proof of concept in the India AIAE instance; all times in IST.",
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
      sourceType: "Workshop notes",
      summary:
        "Notes from the discovery session, read to capture decisions the brief left open.",
      reference: true,
      preview: {
        tags: ["Discovery", "IN", "Reference"],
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
      sourceType: "Workflow register",
      summary:
        "Each segment here became a journey AIAE checks its work against.",
      reference: true,
      preview: {
        tags: ["Workflows", "IN", "Reference"],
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
      sourceType: "Approved templates",
      summary:
        "Wording already signed off, so AIAE reuses it rather than rewriting it.",
      reference: true,
      preview: {
        tags: ["Templates", "IN", "Reference"],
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
      sourceType: "Consent rules",
      summary:
        "Read for the per-channel consent and do-not-contact rules every journey must respect.",
      reference: true,
      preview: {
        tags: ["Compliance", "IN", "Reference"],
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
      sourceType: "Field list",
      summary:
        "The intake fields this system starts from, mapped into the new data model.",
      reference: true,
      preview: {
        tags: ["Data dictionary", "IN", "Reference"],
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
const documentRules =
  "PDF, Word, Excel, PowerPoint, CSV or text · 20 MB per file";

/**
 * What intake recorded for each reference document: owner, region, version,
 * date, provenance and whether it may be processed. Keyed by document id.
 */
const referenceIntake = {
  "doc-001": { ownerId: "dir-001", region: "India", version: "v1.0", date: "2026-08-21", provenance: "Provided by the business", permission: "permitted" },
  "doc-002": { ownerId: "dir-001", region: "India", version: "v1", date: "2026-09-04", provenance: "Workshop or meeting notes", permission: "permitted" },
  "doc-003": { ownerId: "dir-001", region: "India", version: "v3", date: "2026-09-10", provenance: "Provided by the business", permission: "permitted" },
  "doc-004": { ownerId: "dir-011", region: "India", version: "v2", date: "2026-08-30", provenance: "Internal MetLife repository", permission: "permitted" },
  "doc-005": { ownerId: "dir-002", region: "India", version: "v4", date: "2026-07-15", provenance: "Regulator or industry body", permission: "permitted" },
  "doc-006": { ownerId: "dir-002", region: "India", version: "v1", date: "2026-09-12", provenance: "Provided by the business", permission: "permitted" },
};

/**
 * Who approves what on a new system. These start as the workspace defaults —
 * the wizard only changes the people who differ for this system.
 *
 * `advanced` roles are folded under a heading rather than shown up front.
 */
const systemApproverRoles = [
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
    id: "qa-lead",
    role: "MetLife QA Lead",
    personId: "dir-004",
    hint: "Approves and locks the POC test specification",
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
    role: "AIAE Technical Reviewer",
    personId: "dir-001",
    hint: "Reviews code changes",
    advanced: true,
  },
  {
    id: "technical-lead",
    role: "Technical Lead",
    personId: "dir-005",
    hint: "Approves the BRD, the build plan and the repository baseline",
  },
  {
    id: "repository-owner",
    role: "Repository Owner",
    personId: "dir-007",
    hint: "Confirms the repository baseline and branch protection",
    advanced: true,
  },
  {
    id: "it-platform-owner",
    role: "MetLife IT / Platform Owner",
    personId: "dir-006",
    hint: "Owns access, environment and platform tickets",
    advanced: true,
  },
];

/** Stage-based review assignments for new-project onboarding only. */
const systemReviewStages = [
  { id: "context", title: "Context", hint: "Context package and repository baseline.", defaultRoleId: "data-owner" },
  { id: "requirements", title: "Requirements", hint: "Business scope, feasibility and expected results.", defaultRoleId: "business-owner" },
  { id: "data-design", title: "Data Design", hint: "Mappings, data flows and the ER model.", defaultRoleId: "data-owner" },
  { id: "solution-design", title: "Solution Design", hint: "System, infrastructure and AI architecture.", defaultRoleId: "design-reviewer-2" },
  { id: "test-cases", title: "Test Cases", hint: "Requirement coverage, cases and expected results.", defaultRoleId: "qa-lead" },
  { id: "interactive-prototype", title: "Interactive Prototype", hint: "Interactive screens and workflow review.", defaultRoleId: "design-reviewer-1" },
  { id: "synthetic-test-data", title: "Synthetic Test Data", hint: "Generated or uploaded records, ER validation and dataset approval.", defaultRoleId: "qa-lead" },
  { id: "implementation-plan", title: "Implementation Plan", hint: "Build tasks, dependencies and estimates.", defaultRoleId: "technical-lead" },
  { id: "application-testing-handover", title: "Application Testing & Handover", hint: "Regression, test evidence, the handover pack and Business UAT sheet.", defaultRoleId: "qa-lead" },
].map((stage) => ({
  ...stage,
  personId: systemApproverRoles.find((role) => role.id === stage.defaultRoleId)?.personId,
}));

const stageApproverNote =
  "Build and CI checks run automatically. Assignment does not approve any work or bypass its required checks.";

/** Shown under the approver list, so nobody thinks AIAE approves on its own. */
const approverNote =
  "AIAE prepares evidence. Named people make and record every approval.";

/** Repository defaults for a new system, and what connecting it will trigger. */
const newSystemRepository = {
  provider: "GitHub",
  connectAction: "Connect with PAT",
  pendingNote: "Personal access token",
  demoToken: "demo-github-pat",
  demoNote: "Demo only. Use a sample token; no GitHub request is made.",
  organisation: "pnbmetlife-aiae",
  project: "Lead Nurturing",
  repositories: [
    "aiae-india-lead-nurturing-system",
    "aiae-india-lead-nurturing-shared",
    "aiae-reference-content",
  ],
  repositoryHint: "Dedicated repository for this system.",
  defaultBranch: "main",
  workingBranch: "aiae/aiae-india-lead-nurturing-system",
  branchNote: "Changes go through pull-request review, with no direct writes to the default branch.",
  permissions: [
    "Contents: read and write",
    "Pull requests: read and write",
    "Actions: read",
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
const requirements = [
  {
    id: "req-01",
    code: "REQ-01",
    title: "Capture and de-duplicate leads (phone_e164 or email)",
    systemId: "sys-001",
  },
  {
    id: "req-02",
    code: "REQ-02",
    title: "Respect per-channel consent, opt-out and do-not-contact",
    systemId: "sys-001",
  },
  {
    id: "req-03",
    code: "REQ-03",
    title:
      "Segment by journey (young professional / life event / senior / dormant revival)",
    systemId: "sys-001",
  },
  {
    id: "req-04",
    code: "REQ-04",
    title:
      "Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups",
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
    title: "Messages in the lead’s preferred language (English or Hindi)",
    systemId: "sys-001",
  },
];

/** Said under every search result set, so the limit is never a surprise. */
const searchScopeNote =
  "Search is limited to the region workspace assigned through your sign-in.";

/**
 * The system home page.
 *
 * Everything the overview states about a system is gathered here — the blueprint
 * agreed so far, what has been produced, and who owns it — so the page never
 * hard-codes facts that the rest of the app also needs to agree with.
 */
const systemOverview = {
  /**
   * The next thing to do, which is what the Continue button opens. The question
   * count is left out on purpose — it is derived from `systemFiles`, so the
   * overview, the Files panel and the conversation can never disagree about it.
   */
  nextStep: {
    prefix: "Continue the conversation",
    module: "context",
    view: "clarification",
  },

  /** Core operational parameters agreed across discovery and requirements. */
  blueprint: {
    rows: [
      {
        label: "Target Audiences",
        value: "Senior customer, Young professional",
      },
      { label: "Delivery Channels", value: "WhatsApp, SMS, Email" },
      {
        label: "Primary Match Key",
        value: "phone_e164",
        mono: true,
        suffix: "Canonical",
      },
      {
        label: "Contact Window",
        value: "09:00–21:00 IST",
        suffix: "Max 3 follow-ups",
      },
      {
        label: "Sales Handoff",
        value: "Salesforce Queue",
        suffix: "at priority score ≥ 80 or call request",
      },
      { label: "Supported Languages", value: "English, Hindi" },
    ],
    /** What the blueprint above was derived from. */
    basedOn: { documents: 6, answers: 9 },
  },

  /** Signed-off specifications and who owns them. */
  deliverables: [
    {
      id: "context-package",
      title: "Context Package",
      detail: "Version 1 · 4 sections",
      status: "In review",
      action: "View",
      to: "context",
    },
    {
      id: "requirements",
      title: "Requirements",
      detail: "10 functional rules",
      status: "Active",
      action: "Open",
      to: "requirements",
    },
  ],

  owners: [
    { label: "Business Owner", personId: "dir-001" },
    { label: "Data Owner", personId: "dir-002" },
  ],

  /** Shown as a repository chip, truncated rather than wrapped. */
  repositoryLabel: "aiae-india-lead-nurtur…",
};

/**
 * Settings for one system, as opposed to the workspace settings that apply to
 * all of them. Defaults here come from the workspace, which is what the note
 * under People is telling the reader.
 */
const systemSettings = {
  intro: "Details, people and the code repository for this system.",

  sections: [
    { id: "general", label: "General" },
    { id: "people", label: "People" },
    { id: "versions", label: "Versions" },
    { id: "repository", label: "Repository" },
    { id: "archive", label: "Archive" },
  ],

  general: {
    blurb: "The name and purpose everyone sees for this system.",
    nameHint: "Describe the market, journey and outcome.",
    shortName: "Lead Nurturing System",
    /** Empty until the owner states an outcome — the field is there to prompt it. */
    mainGoal: "",
  },

  people: {
    blurb:
      "Who approves each stage of this system. Defaults come from the workspace.",
    approvers: [
      { id: "business-owner", role: "Business Owner", personId: "dir-001" },
      { id: "data-owner", role: "Data Owner", personId: "dir-002" },
      { id: "technical-owner", role: "Technical Owner", personId: "dir-003" },
      { id: "code-reviewer", role: "AIAE Technical Reviewer", personId: "dir-001" },
      { id: "qa-lead", role: "MetLife QA Lead", personId: "dir-004" },
      { id: "technical-lead", role: "Technical Lead", personId: "dir-005" },
      { id: "repository-owner", role: "Repository Owner", personId: "dir-007" },
      { id: "it-platform-owner", role: "MetLife IT / Platform Owner", personId: "dir-006" },
    ],
  },

  repository: {
    blurb:
      "Where AIAE stores this system’s code. It builds on feature branches that merge into development, and hands MetLife a development → main pull request; it never changes the main branch.",
    provider: "Azure Repos",
    connectionNote: "Connected",
    organisation: "pnbmetlife-aiae",
    area: "Lead Nurturing",
    repository: "aiae-india-lead-nurturing-system",
    mainBranch: "main",
    workingBranch: "development",
    connectedAt: "14 Oct 2026 · 16:03 IST",
  },

  archive: {
    blurb:
      "Archiving hides the system from the portfolio and stops any work in progress. Approvals and decisions are kept.",
  },
};

/**
 * The Files panel: what the system's sources are, what AIAE has made from them,
 * and what it will make next.
 *
 * The upcoming list is the point of the panel — it names the documents ahead so
 * nobody has to ask what a lifecycle module will actually produce.
 */
const systemFiles = {
  questionsTotal: 11,
  questionsAnswered: 0,
  createdTotal: 11,
  /** Sources intake held back and sent back, with the reason given. */
  returnedSources: [
    {
      id: "doc-ret-001",
      name: "Old_Lead_Export_2024.xlsx",
      type: "XLSX",
      size: "6.2 MB",
      guardrail: "unreadable",
      reason: "The file is password protected and could not be opened.",
      returned: true,
    },
  ],
  upcoming: [
    {
      id: "context-scope",
      title: "Objective and scope basis",
      module: "Context",
      next: true,
    },
    { id: "source-register", title: "Source register", module: "Context" },
    { id: "lead-journey-map", title: "Lead journey map", module: "Context" },
    { id: "requirements-doc", title: "Requirements", module: "Requirements" },
    { id: "data-mapping", title: "Data mapping", module: "Data" },
    { id: "database-design", title: "Database design", module: "Data" },
    {
      id: "architecture-diagram",
      title: "Architecture diagram",
      module: "Design",
    },
    { id: "html-prototype", title: "HTML prototype", module: "Design" },
    { id: "build-plan", title: "Build plan", module: "Plan" },
    { id: "test-scenarios", title: "Test scenarios", module: "Plan" },
    { id: "evidence-report", title: "Test report", module: "Test" },
  ],
  decisions: [],
};

/**
 * The system conversation.
 *
 * AIAE answers from what is in this system, so the opening line is built from
 * the system's own state rather than written here — only the things that are
 * genuinely fixed about the panel live in this file.
 */
const systemChat = {
  /** Offered under the opening message, before anything has been asked. */
  suggestions: [
    "What should I do next?",
    "How far along is this system?",
    "Where are my documents?",
    "Who approves each stage?",
  ],
  composerPlaceholder: "Ask about this system…",
  footnote:
    "AIAE answers from this system’s documents and decisions. It never approves anything.",
};

/**
 * The clarification questions, in the shape the backend sends them
 * (ClarificationQuestionResponse), camelCased.
 *
 * AIAE asks these because the uploaded documents leave a material gap, an
 * ambiguity or a conflict, not because it wants an interview. One decision per
 * question, most blocking first.
 *
 *  - topic:             short category label.
 *  - reason:            why AIAE is asking; for a conflict, the competing positions.
 *  - required:          the Context Package cannot be accurate without the answer.
 *  - sourceReferences:  text naming the evidence. May be empty when the
 *                       information is absent from every document.
 *  - answerMode:        "single_choice" | "multiple_choice" | "free_text".
 *  - suggestedAnswers:  2–7 evidence-backed options for the choice modes; none
 *                       for free_text. The UI has its own "Other", so the
 *                       backend's "Other" entry is not repeated here.
 *  - ifSkipped:         frontend only, not in the API: what AIAE does when the
 *                       owner is not sure. Shown in the Context Package.
 */
const clarificationQuestions = [
  {
    id: "q01",
    answerHint: "Name the authoritative document and any exceptions.",
    topic: "Source of truth",
    question:
      "When the uploaded documents disagree, which source should AIAE treat as the current source of truth?",
    reason:
      "The BRD (v1.0) and the Workflows sheet (v3) describe the follow-up cadence differently, and the Consent rules PDF restricts the contact windows both of them assume. AIAE records the choice and still shows every conflict it finds.",
    required: true,
    sourceReferences: [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      "IN_Workflows_and_Segments_v3.xlsx",
      "IN_Consent_DND_Contact_Rules.pdf",
    ],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "No source is treated as the winner, so AIAE asks you at each conflict instead of resolving it.",
  },
  {
    id: "q02",
    answerHint: "List the lead sources and systems that hold their data.",
    topic: "Lead sources",
    question: "Where do your leads and their data come from?",
    reason:
      "Each confirmed source becomes a node in the data mapping. The Lead intake fields file lists the fields, but not the systems they come from.",
    required: true,
    sourceReferences: ["IN_Lead_Intake_Fields.csv"],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "The data mapping starts from the sources found in the documents only; missing sources are added later at extra cost.",
  },
  {
    id: "q03",
    answerHint: "List permitted channels and relevant consent rules.",
    topic: "Channels",
    question: "Which channels will contact your leads?",
    reason:
      "The BRD names Email, SMS and WhatsApp. Every channel needs consent, contact rules and approved wording.",
    required: true,
    sourceReferences: [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      "IN_Consent_DND_Contact_Rules.pdf",
    ],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Channels are taken from the BRD (Email, SMS, WhatsApp) until confirmed, and each is marked as an assumption.",
  },
  {
    id: "q04",
    answerHint: "Describe the workflows and segments in scope.",
    topic: "Scope",
    question: "Which workflows or lead segments should this system cover?",
    reason:
      "This defines the journeys included in the first version. The Workflows sheet lists more journeys than the BRD describes.",
    required: true,
    sourceReferences: [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      "IN_Workflows_and_Segments_v3.xlsx",
    ],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "All workflows named in the documents are drafted; scope may be wider than the first version needs.",
  },
  {
    id: "q05",
    answerHint: "List the products and any exclusions.",
    topic: "Products",
    question: "Which products are in scope?",
    reason:
      "Messages may use only approved information for the selected products.",
    required: true,
    sourceReferences: ["IN_Approved_Templates_EN_HI.xlsx"],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Product wording is limited to what the approved templates already cover.",
  },
  {
    id: "q06",
    answerHint: "Name the destination and responsible team.",
    topic: "Handoff",
    question: "Where should qualified leads go?",
    reason: "The destination receives the lead and the advisor summary.",
    required: true,
    sourceReferences: ["PNBMetLife_Lead_Nurturing_BRD_v1.0.docx"],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Handoff is drafted to the sales destination in the BRD and marked as an assumption.",
  },
  {
    id: "q07",
    answerHint: "Describe the main business outcome.",
    topic: "Goal",
    question: "What is the main goal of this system?",
    reason: "AIAE traces requirements and monitoring back to this outcome.",
    required: true,
    sourceReferences: [],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "The goal is read from the BRD summary and marked as an assumption.",
  },
  {
    id: "q08",
    answerHint: "List the measures, definitions and targets if known.",
    topic: "Success measures",
    question: "How will success be measured?",
    reason:
      "No document states a target. Without measures, requirements and monitoring cannot be traced to an outcome.",
    required: true,
    sourceReferences: [],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Success measures are not fixed, so requirements and monitoring cannot be traced to an outcome yet.",
  },
  {
    id: "q09",
    answerHint: "Identify which documents are approved and which are drafts.",
    topic: "Document status",
    question:
      "Are the 6 uploaded items approved references, working drafts, or a mix?",
    reason:
      "Working drafts are never presented as approved policy or approved message wording.",
    required: false,
    sourceReferences: [],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Every uploaded item is treated as a working draft, never as approved policy or wording.",
  },
  {
    id: "q10",
    answerHint: "Specify which fields should be considered for mapping.",
    topic: "Data fields",
    question:
      "I found 3 spreadsheet or field-list files. Should AIAE use every column as a candidate field?",
    reason:
      "This controls the first data-mapping draft; every mapped field is still reviewed later.",
    required: false,
    sourceReferences: [
      "IN_Workflows_and_Segments_v3.xlsx",
      "IN_Approved_Templates_EN_HI.xlsx",
      "IN_Lead_Intake_Fields.csv",
    ],
    answerMode: "free_text",
    suggestedAnswers: [],
    ifSkipped:
      "Only fields confirmed later are mapped; the first mapping draft will be shorter.",
  },
];

/**
 * What AIAE understood.
 *
 * Every statement is kept beside the sources it came from, and a source that
 * disagrees with another is shown as a conflict rather than quietly resolved —
 * a decision the owner has not made yet must not look decided.
 */
const understanding = {
  headline:
    "Built from your accepted sources and clarification answers. Every statement remains linked to its source.",
  /** Left as a count so it can only ever describe the topics actually listed. */
  topics: [
    {
      id: "goal",
      category: "Process",
      label: "Goal & measures",
      confidence: "high",
      statement:
        "Nurture consented leads with approved educational messages and pass ready leads to sales.",
      sources: ["India BRD v0.9"],
      evidence: [
        {
          quote:
            "Nurture consented leads with approved educational messages and pass ready leads to sales.",
          source: "India BRD v0.9",
        },
      ],
    },
    {
      id: "journeys",
      category: "Process",
      label: "Journeys & scenarios",
      confidence: "review",
      statement:
        "7 proposed journeys, from young professional to web-to-call. Survey reminder only for incomplete surveys.",
      sources: ["India BRD v0.9", "Journeys sheet"],
      conflict: {
        title: "Two sources disagree about the survey reminder",
        detail: "Answer the clarification question to resolve this.",
      },
      evidence: [
        {
          quote: "7 proposed journeys, from young professional to web-to-call.",
          source: "India BRD v0.9",
        },
        {
          quote: "Survey reminder only for incomplete surveys.",
          source: "Journeys sheet",
          conflict: true,
        },
      ],
    },
    {
      id: "data",
      category: "Data",
      label: "Data sources",
      confidence: "high",
      statement:
        "Lead intake has 10 fields including phone_e164 and consent_active. phone_e164 is a better match key than email.",
      sources: ["Lead intake fields", "Discovery call notes"],
      pending: [
        {
          id: "data-refresh",
          kind: "gap",
          text: "No document says how often lead intake fields are refreshed.",
          sources: ["Lead intake fields"],
        },
      ],
      evidence: [
        {
          quote:
            "Lead intake has 10 fields including phone_e164 and consent_active.",
          source: "Lead intake fields",
        },
        {
          quote: "phone_e164 is a better match key than email.",
          source: "Discovery call notes",
        },
      ],
    },
    {
      id: "channels",
      category: "Channel",
      label: "Channels",
      confidence: "high",
      statement:
        "Email, SMS and WhatsApp template messages only. Messages in English or Hindi.",
      sources: ["Consent & DNC rules"],
      evidence: [
        {
          quote: "Email, SMS and WhatsApp template messages only.",
          source: "Consent & DNC rules",
        },
      ],
    },
    {
      id: "consent",
      category: "Constraint",
      label: "Consent & contact rules",
      confidence: "high",
      statement:
        "Consent is recorded per channel; consent_active must be true. Do-not-contact list checked before every message. Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.",
      sources: ["Consent & DNC rules"],
      pending: [
        {
          id: "consent-window",
          kind: "decision",
          text: "The contact window 09:00–21:00 IST is proposed, not approved.",
          sources: ["Consent & DNC rules"],
        },
      ],
      evidence: [
        {
          quote:
            "Consent is recorded per channel; consent_active must be true.",
          source: "Consent & DNC rules",
        },
        {
          quote: "Do-not-contact list checked before every message.",
          source: "Consent & DNC rules",
        },
        {
          quote:
            "Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.",
          source: "Consent & DNC rules",
        },
      ],
    },
    {
      id: "handoff",
      category: "Process",
      label: "Handoff",
      confidence: "high",
      statement: "Handoff to sales at a priority score of 80.",
      sources: ["India BRD v0.9"],
      evidence: [
        {
          quote: "Handoff to sales at a priority score of 80.",
          source: "India BRD v0.9",
        },
      ],
    },
    {
      id: "tests",
      category: "Test",
      label: "Tests",
      confidence: "high",
      statement: "No existing test cases; AIAE will propose them.",
      sources: [],
      evidence: [
        {
          quote: "No existing test cases; AIAE will propose them.",
          source: "India BRD v0.9",
        },
      ],
    },
  ],
};

/** Choices for recording how an open item will be handled. */
const pendingPriorities = ["High", "Medium", "Low"];
const pendingTreatments = ["Follow up", "Hold"];

/**
 * The Context Package — the one document Context ends by producing.
 *
 * Each section keeps its own shape because each answers a different question:
 * what AIAE understood, what it read, the path a lead takes, and what is still
 * assumed rather than sourced.
 */
const contextPackage = {
  version: "Version 1",
  status: "Draft",
  /** The agent's own account of the work, shown while it is happening. */
  draftSteps: [
    "Drafting the objective and scope basis…",
    "Drafting the source register…",
    "Drafting the lead journey map…",
    "Drafting the assumptions and open questions…",
    "Drafting the clarification register…",
  ],
  agentNote:
    "Synthesises verified sources, understanding facts, and journey rules into the executive Context Package",
  sections: [
    {
      id: "scope",
      title: "Objective and scope basis",
      blurb:
        "What the system is for, what it covers, what it leaves out, and how success is judged.",
      objective:
        "Re-engage consented web and campaign leads with approved messages, and hand ready leads to sales faster.",
      scopeBasis:
        "Scope comes from the India BRD v1.0 and the workflows and segments in the uploaded sources. Wording without approval is left out.",
      /* Every statement names where it came from. A measure nobody wrote in a
         document comes from the owner's own answer. */
      constraints: [
        {
          text: "Development environment only. This is a proof of concept, not a production system.",
          sources: ["PNBMetLife_Lead_Nurturing_BRD_v1.0.docx"],
        },
        {
          text: "All times are in IST.",
          sources: ["IN_Consent_DND_Contact_Rules.pdf"],
        },
        {
          text: "Only approved templates in English and Hindi; every send checks consent and do-not-contact first.",
          sources: [
            "IN_Approved_Templates_EN_HI.xlsx",
            "IN_Consent_DND_Contact_Rules.pdf",
          ],
        },
      ],
      successMeasures: [
        { text: "Survey completion", sources: ["Conversation answer"] },
        { text: "Time to sales", sources: ["Conversation answer"] },
        { text: "Reply rate", sources: ["Conversation answer"] },
        { text: "Unsubscribe rate", sources: ["Conversation answer"] },
      ],
    },
    {
      id: "sources",
      title: "Source register",
      blurb: "Each input with its owner, version, date, permission and status.",
      inputs: [
        {
          name: "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
          owner: "Arjun Mehta",
          version: "v1.0",
        },
        {
          name: "IN_Workflows_and_Segments_v3.xlsx",
          owner: "Arjun Mehta",
          version: "v3",
        },
        {
          name: "IN_Consent_DND_Contact_Rules.pdf",
          owner: "Arjun Mehta",
          version: "1.0",
        },
        {
          name: "IN_Lead_Intake_Fields.csv",
          owner: "Arjun Mehta",
          version: "1.0",
        },
        {
          name: "IN_Discovery_Workshop_Notes_2026-09.docx",
          owner: "Arjun Mehta",
          version: "1.0",
        },
        {
          name: "IN_Approved_Templates_EN_HI.xlsx",
          owner: "Arjun Mehta",
          version: "1.0",
        },
      ],
      added: "14 Oct 2026",
      permission: "Internal",
      read: "Read · 3 facts",
    },
    {
      id: "journeys",
      title: "Lead journey map",
      blurb: "Sign-up to advisor handoff, with the rule at each step.",
      stepNote: "from sign-up to advisor handoff",
      rule: "Rule taken from your answers; confirmed in the requirements.",
      steps: [
        "Web / campaign lead capture",
        "Consent + do-not-contact check",
        "Email, SMS, WhatsApp nurture",
        "Priority score",
        "Sales / call-centre handoff",
      ],
    },
    {
      id: "assumptions",
      title: "Assumptions",
      blurb:
        "What the sources call an assumption or a proposal. Nothing here is approved.",
      assumptions: [
        {
          text: "Contact window 09:00–21:00 IST is proposed until Compliance confirms.",
          sources: ["IN_Consent_DND_Contact_Rules.pdf"],
        },
        {
          text: 'Wording without approval is marked "Not approved".',
          sources: ["IN_Approved_Templates_EN_HI.xlsx"],
        },
      ],
    },
    {
      id: "open",
      title: "Open items",
      blurb:
        "What is still unknown or undecided. Approving this package does not resolve them.",
    },
    {
      id: "register",
      title: "Clarification register",
      blurb:
        "Every question AIAE asked, what was answered or skipped, and what that changes.",
    },
  ],
};

/** The gate that ends Context: who signs, and the question they answer. */
const contextGate = {
  question: "Understanding and scope basis accepted for BRD generation?",
  signers: [
    { id: "data", role: "Data Owner", note: "Named source owner", personId: "dir-002" },
    { id: "business", role: "Business Owner", note: "Business / Product Owner", personId: "dir-001" },
  ],
};

/**
 * Approval G2 ends the Requirements stage. Both named owners approve the same
 * version before the next stage opens; asking for changes revises the stage and
 * both approve the new version.
 */
const requirementGate = {
  code: "G2",
  question: "Are these requirements, and the check for each, agreed?",
  unlocks: "Sources and mapping",
  signers: [
    { id: "business", role: "Business Owner", note: "Owns the scope and outcomes", personId: "dir-001" },
    { id: "technical", role: "Technical Owner", note: "Owns what can be built and tested", personId: "dir-003" },
  ],
};

/**
 * The Requirements stage for the India Lead Nurturing System.
 *
 * AIAE drafts these from the approved Context Package, so every requirement
 * carries where it came from, why it matters and how a tester proves it. The
 * open questions are the rules the approved sources do not settle on their own;
 * answering one folds the chosen rule into the requirement it affects.
 */
const requirementDetails = {
  version: 1,
  status: "Draft",
  businessOwner: "Priya Sharma",

  scope: {
    body: "A lead nurturing system for PNB MetLife India that captures website and campaign leads, contacts each lead only on channels they consented to, sends approved messages in their preferred language and hands ready leads to sales. It is a proof of concept: MetLife leads validation and any wider use is a separate decision.",
    facts: [
      { label: "Market", value: "India · proof of concept · times in IST" },
      {
        label: "Channels",
        value: "Email (Adobe Campaign), SMS, WhatsApp template messages",
      },
      { label: "Languages", value: "English and Hindi (Tamil later)" },
      { label: "Handoff", value: "Sales destination at a priority score of 80" },
    ],
    cites: ["India BRD · Goals"],
  },

  /** The POC BRD summary: the baseline later stages trace back to. */
  brd: {
    objective:
      "Re-engage consented web and campaign leads with approved messages, and hand ready leads to sales faster.",
    inScope: [
      "Lead capture and de-duplication",
      "Per-channel consent and do-not-contact checks",
      "Journey segments, contact window and follow-ups",
      "Approved templates in English and Hindi",
      "Priority score and sales handoff",
    ],
    dependencies: [
      "Approved Context Package, Version 1",
      "SMS and WhatsApp provider access (Enabler readiness)",
      "Compliance confirmation of the contact window",
    ],
    gate: "The Business Owner and the Technical Owner approve the BRD, scope baseline and requirement baseline.",
  },

  /** Priority and what each requirement leaves out. Kept by requirement id. */
  itemExtras: {
    "REQ-01": { priority: "Must", exclusions: "Merging leads across different people with similar details." },
    "REQ-02": { priority: "Must", exclusions: "Inferring marketing consent from a service interaction." },
    "REQ-03": { priority: "Should", exclusions: "Product recommendation and open-ended assistants." },
    "REQ-04": { priority: "Must", exclusions: "Voice bots and automated calls." },
    "REQ-05": { priority: "Must", exclusions: "Machine-learned scoring; the score is rule-based." },
    "REQ-06": { priority: "Should", exclusions: "Tamil templates; they come in a later approved version." },
  },

  items: [
    {
      id: "REQ-01",
      title: "Capture and de-duplicate leads (phone_e164 or email)",
      flowStage: "capture",
      dependencies: [],
      businessReason:
        "Creates one trusted lead record before routing, messaging or sales handoff begins.",
      statement:
        "Capture website and campaign form leads and keep one record per person, matched by phone number (E.164) or email.",
      acceptance:
        "A person who submits two forms with the same phone number is stored once, with both sources recorded.",
      status: "reviewed",
      cites: ["Lead form fields · phone_e164"],
      rewrite: {
        statement:
          "Capture every website and campaign lead, and keep a single record per person, matched on phone_e164 or email.",
        acceptance:
          "Two forms from the same phone number create one lead that lists both sources.",
      },
    },
    {
      id: "REQ-02",
      title: "Respect per-channel consent, opt-out and do-not-contact",
      flowStage: "consent",
      dependencies: ["REQ-01"],
      businessReason:
        "Prevents contact on a channel the lead has not approved and protects do-not-contact choices.",
      statement:
        "Contact a lead on a channel only with valid consent for that channel. Opt-outs and the do-not-contact list are checked before every message.",
      acceptance:
        "No email, SMS or WhatsApp message goes to a lead without consent for that channel, or to a lead on the do-not-contact list.",
      status: "reviewed",
      cites: ["Consent policy · per channel"],
      rewrite: {
        statement:
          "Before every message, check that the lead consented to that channel, has not opted out and is not on the do-not-contact list.",
        acceptance:
          "A lead without consent for a channel, or on the do-not-contact list, never receives a message on it.",
      },
    },
    {
      status: "drafted",
      id: "REQ-03",
      title:
        "Segment by journey (young professional / life event / senior / dormant revival)",
      flowStage: "routing",
      dependencies: ["REQ-01"],
      businessReason:
        "Ensures each lead follows one relevant journey instead of receiving conflicting messages.",
      statement:
        "Put each lead into one journey using survey answers and age: young professional, life event, senior customer or dormant revival.",
      acceptance:
        "Each lead lands in exactly one journey that matches its answers.",
      cites: ["Journeys · segments"],
      rewrite: {
        statement:
          "Use the survey answers and age to place each lead in one journey: young professional, life event, senior customer or dormant revival.",
        acceptance:
          "Every lead is in exactly one journey that fits its answers.",
      },
    },
    {
      status: "drafted",
      id: "REQ-04",
      title:
        "Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups",
      flowStage: "nurture",
      dependencies: ["REQ-02", "REQ-03"],
      businessReason:
        "Controls when and how often the lead is contacted so the journey stays consistent and compliant.",
      statement:
        "Send messages only between 09:00 and 21:00 IST (proposed), with at most 3 follow-ups per journey.",
      acceptance:
        "A message due at 22:00 IST waits until 09:00 IST, and a 4th follow-up is never sent.",
      cites: ["Consent policy · contact window"],
      rewrite: {
        statement:
          "Only send between 09:00 and 21:00 IST (proposed), and never more than 3 follow-ups in a journey.",
        acceptance:
          "A message due at 22:00 IST is held until 09:00 IST, and no lead gets a 4th follow-up.",
      },
    },
    {
      status: "drafted",
      id: "REQ-05",
      title: "Priority handoff to sales at a score of 80",
      flowStage: "handoff",
      dependencies: ["REQ-03", "REQ-04"],
      businessReason:
        "Ensures sales receives ready leads with enough context to take the next action.",
      statement:
        "Score priority (rule-based) from message opens, clicks and replies. Leads at 80+ go to sales with a handoff summary.",
      acceptance:
        "A lead at 80+ reaches the sales destination with its summary and the reasons for its score.",
      cites: ["India BRD · Sales handoff"],
      rewrite: {
        statement:
          "Raise the priority score (rule-based) on opens, clicks and replies, and send leads at 80+ to sales with a summary.",
        acceptance:
          "A lead at 80+ arrives at the sales destination with its summary and score reasons.",
      },
    },
    {
      status: "drafted",
      id: "REQ-06",
      title: "Messages in the lead’s preferred language (English or Hindi)",
      flowStage: "nurture",
      dependencies: ["REQ-02", "REQ-03"],
      businessReason:
        "Controls when and how often the lead is contacted so the journey stays consistent and compliant.",
      statement:
        "Use the lead’s preferred language for every message, English or Hindi, from approved templates. WhatsApp uses template messages only.",
      acceptance:
        "A lead who chose Hindi gets every message in Hindi from an approved template.",
      cites: ["India BRD · Languages"],
      rewrite: {
        statement:
          "Send every message in the language the lead chose (English or Hindi), using approved templates only. WhatsApp messages are templates only.",
        acceptance:
          "A lead who prefers Hindi receives every message in Hindi from an approved template.",
      },
    },
  ],

  nonFunctional: [
    {
      id: "NFR-01",
      title: "Use India time consistently",
      text: "Evaluate contact windows, schedule messages and show business reports in IST.",
      verification:
        "Test messages due at 08:59, 09:00, 21:00 and 21:01 IST. The system must send or hold each message at the correct boundary.",
      status: "Ready to test",
    },
    {
      id: "NFR-02",
      title: "Keep lead data in India",
      text: "Store and process lead data, uploaded files, backups and operational logs only in the approved India hosting boundary.",
      verification:
        "Review the deployment, storage, backup and logging locations before handoff and confirm that customer data is not sent outside the approved boundary.",
      status: "Compliance confirmation required",
    },
    {
      id: "NFR-03",
      title: "Send approved message versions only",
      text: "SMS and WhatsApp can use only the active version of a template approved for the selected channel and language.",
      verification:
        "An active approved template sends successfully. A missing, retired or unapproved template is blocked and the reason is recorded.",
      status: "Template owner confirmation required",
    },
    {
      id: "NFR-04",
      title: "Make every automated decision traceable",
      text: "Record each send, hold, block and sales handoff with the lead, outcome, rule, rule version and time of the decision.",
      verification:
        "Choose one recorded outcome and trace it back to the exact rule version and source information that produced it.",
      status: "Ready to test",
    },
  ],

  measures: [
    {
      id: "SM-01",
      title: "Survey completion rate",
      text: "Compare the share of eligible nurtured leads who complete the survey with the approved current-campaign baseline.",
      target:
        "Improve on the approved baseline; the Business Owner confirms the numeric target before the POC demonstration.",
      calculation:
        "Completed surveys divided by eligible nurtured leads during the same reporting period.",
    },
    {
      id: "SM-02",
      title: "Consent breaches",
      text: "Measure confirmed outbound messages sent without valid channel consent or sent to a do-not-contact lead.",
      target: "0 confirmed consent breaches.",
      calculation:
        "Count confirmed invalid sends. Report messages blocked by the consent check separately as prevented sends.",
    },
    {
      id: "SM-03",
      title: "Timely sales handoff",
      text: "Measure how quickly a lead with a priority score of 80 or more reaches the selected sales destination with its handoff summary.",
      target: "Every eligible lead reaches sales on the same business day.",
      calculation:
        "Time the handoff from the first qualifying score to confirmed receipt by the sales destination, and report any failures.",
    },
  ],

  assumptions: [
    {
      id: "AS-01",
      title: "The contact window is 09:00–21:00 IST",
      text: "AIAE uses this proposed window for the draft journeys until Compliance confirms or changes it.",
      impact:
        "Message schedules and contact-window tests cannot be finalized until the window is confirmed.",
      confirmedBy: "Compliance",
    },
    {
      id: "AS-02",
      title: "SMS and WhatsApp providers will be available",
      text: "The selected providers, test access, credentials and webhook documentation will be available before channel integration starts.",
      impact:
        "SMS and WhatsApp integration and end-to-end testing cannot finish without provider access.",
      confirmedBy: "Integration Owner",
    },
    {
      id: "AS-03",
      title: "Version 1 supports English and Hindi",
      text: "Tamil message templates are outside this POC and will be added in a later approved version.",
      impact: "The POC needs an agreed fallback for a lead who requests Tamil.",
      confirmedBy: "Business Owner",
    },
  ],

  /** Rules the approved sources do not settle. Answering one updates the requirement it affects. */
  questions: [
    {
      id: "RQ-1",
      affects: "REQ-02",
      topic: "Consent",
      text: "If a lead replies STOP to an SMS, should email stop too?",
      why: "REQ-02 checks consent per channel. A STOP reply is clear for SMS, but the policy does not say whether it covers email.",
      impact:
        "This decision controls whether an SMS opt-out also blocks email. Until it is confirmed, AIAE cannot finalize or test the cross-channel suppression rule in REQ-02.",
      cites: ["Consent policy · opt-out"],
      options: [
        {
          value: "sms",
          label: "No, SMS only",
          effect:
            "A STOP reply to an SMS stops SMS only.",
        },
        {
          value: "all",
          label: "Yes, every channel",
          effect: "A STOP reply to an SMS stops every channel.",
        },
      ],
      defaultValue: "sms",
    },
    {
      id: "RQ-2",
      affects: "REQ-06",
      topic: "Language",
      text: "Which language should the first message use when a lead hasn’t chosen one?",
      why: "REQ-06 uses the preferred language, but some campaign forms do not ask for it.",
      impact:
        "This decision sets the default first-message language. Until it is confirmed, AIAE cannot fully test the language fallback in REQ-06.",
      cites: ["Lead form fields · channel_pref"],
      options: [
        {
          value: "en",
          label: "English",
          effect: "Without a preference, the first message is in English.",
        },
        {
          value: "hi",
          label: "Hindi",
          effect: "Without a preference, the first message is in Hindi.",
        },
        {
          value: "ask",
          label: "Ask in the first message",
          effect:
            "Without a preference, the first message asks which language the lead prefers.",
        },
      ],
      defaultValue: "en",
    },
  ],

  /** What approval hands on to the next stage. */
  approvesUnlock:
    "Approving locks the requirement baseline and unlocks Sources and mapping, the next stage.",

  /** Shown while AIAE prepares the draft the first time the stage is opened. */
  prepareSteps: [
    { id: "context", label: "Reading the approved Context Package" },
    { id: "draft", label: "Drafting requirements and acceptance checks" },
    { id: "ambiguities", label: "Finding ambiguities that need a decision" },
    { id: "dependencies", label: "Linking requirement dependencies" },
  ],
};

/**
 * The Data stage: where leads come from before anything can be built on them.
 *
 * AIAE reads the schemas out of the approved Context Package, so each source
 * says where its fields came from and who owns it. A source stays "AI
 * Discovered" until someone confirms it, and the stage is not approvable until
 * every one of them has been.
 */
const dataSources = {
  sources: [
    {
      id: "src-web",
      name: "Web / campaign lead forms",
      system: "Web lead forms",
      table: "Lead form submissions",
      icon: "globe",
      direction: "in",
      owner: "Arjun Mehta",
      /** Can AIAE use it: "documented" (schema only), "sample" (a synthetic sample is permitted) or "unconfirmed". */
      access: "sample",
      /** The requirements that depend on this system. */
      neededBy: ["REQ-01", "REQ-03", "REQ-06"],
      /** A schema that arrived as a file can be replaced; one AIAE read from prose cannot. */
      fromFile: true,
      fieldLabel: "fields",
      cite: "Lead form field list",
      fields: [
        { id: "lead_id", label: "Lead ID", type: "id", samples: ["IN-L-20931"] },
        { id: "full_name", label: "Full name", type: "text", pii: true, samples: ["Ananya Rao"] },
        { id: "email", label: "Email", type: "email", pii: true, samples: ["ananya.rao@example.in"] },
        { id: "phone_e164", label: "Phone (E.164)", type: "phone", pii: true, samples: ["98201 23456"] },
        { id: "source", label: "Campaign source", type: "code", samples: ["term-search"] },
        { id: "product_interest", label: "Product interest", type: "code", samples: ["Term life"] },
        { id: "age", label: "Age", type: "number", pii: true, samples: ["27"] },
        { id: "survey_life_event", label: "Life event", type: "code", samples: ["new job"] },
        { id: "consent_active", label: "Consent (one flag)", type: "bool", samples: ["true"] },
        { id: "consent_timestamp", label: "Consent time", type: "time", samples: ["2026-09-12 11:05"] },
        { id: "channel_pref", label: "Preferred channel", type: "code", samples: ["WhatsApp"] },
      ],
    },
    {
      id: "src-prefs",
      name: "Consent & contact preferences",
      system: "Consent store",
      table: "Per-channel preferences",
      icon: "shield",
      direction: "in",
      owner: "Arjun Mehta",
      access: "documented",
      neededBy: ["REQ-02", "REQ-04"],
      cite: "Consent policy",
      fields: [
        { id: "consent_status", label: "Consent per channel", type: "code", samples: ["email:yes sms:no"] },
        { id: "dnd_flag", label: "Do not contact", type: "bool", samples: ["false"] },
        { id: "updated_at", label: "Last updated", type: "time", samples: ["2026-09-20 10:00"] },
      ],
    },
    {
      id: "src-campaign",
      name: "Adobe Campaign",
      system: "Adobe Campaign",
      table: "Email tracking logs",
      icon: "mail",
      direction: "in",
      owner: "Kavya Reddy",
      access: "documented",
      neededBy: ["REQ-04", "REQ-05"],
      cite: "India BRD",
      fields: [
        { id: "open_time", label: "Email opened", type: "time", samples: ["2026-09-17 12:04"] },
        { id: "click_url", label: "Link clicked", type: "url", samples: ["/term-plans"] },
        { id: "unsubscribe", label: "Unsubscribed", type: "time", samples: ["2026-09-20 09:15"] },
      ],
    },
    {
      id: "src-messaging",
      name: "SMS / WhatsApp provider",
      system: "Messaging provider",
      table: "Delivery receipts and replies",
      icon: "sms",
      direction: "in",
      owner: "Kavya Reddy",
      access: "unconfirmed",
      accessNote:
        "Provider test access is an assumption (AS-02) until the Integration Owner confirms it.",
      neededBy: ["REQ-02", "REQ-04"],
      cite: "India BRD",
      gap: "Provider confirmed in discovery. WhatsApp uses template messages only.",
      fields: [
        { id: "delivery_status", label: "Delivery status", type: "code", samples: ["delivered"] },
        { id: "reply_keyword", label: "Reply keyword", type: "text", samples: ["STOP"] },
      ],
    },
    {
      id: "src-salesforce",
      name: "Sales destination",
      system: "Salesforce",
      table: "Sales / consultation queue",
      icon: "handoff",
      direction: "out",
      owner: "Ananya Das",
      access: "documented",
      neededBy: ["REQ-05"],
      cite: "India BRD",
      gap: "Handoff destination. Confirm the queue in discovery.",
      /** Named in the documents, but its column list has not been supplied yet. */
      fieldCount: 8,
      fieldLabel: "handoff fields",
      fields: [],
    },
  ],
};

/**
 * Approval G3 ends sources and mapping. One Business Owner approves them once
 * every field has a home or a recorded reason.
 */
const mappingGate = {
  code: "G3",
  unlocks: "Data flow",
  signers: [
    { id: "business", role: "Business Owner", note: "Approves the source systems and mapping", personId: "dir-001" },
  ],
};

/** The requirements each target entity serves, so a mapping can be traced to the need behind it. */
const mappingRequirements = {
  lead: ["REQ-01"],
  campaign: ["REQ-01"],
  consent: ["REQ-02"],
  journey_assignment: ["REQ-03"],
  message_event: ["REQ-04"],
  priority_score: ["REQ-05"],
};

/**
 * Field mapping: how the fields read off each source land in the lead
 * nurturing data model.
 *
 * A mapping is Confirmed, an AI suggestion waiting on a yes, or a Conflict
 * where two sources disagree about the same target. Edges that pass through a
 * conversion rule are drawn in two parts, so the rule sits between them.
 */
const fieldMapping = {
  nodes: [
    {
      id: "web",
      source: "src-web",
      title: "Web / campaign lead forms",
      subtitle: "Web lead forms · submissions",
      icon: "globe",
      fields: [
        { id: "lead_id", label: "Lead ID", type: "id" },
        { id: "full_name", label: "Full name", type: "text", pii: true },
        { id: "email", label: "Email", type: "email", pii: true },
        { id: "phone_e164", label: "Phone (E.164)", type: "phone", pii: true },
        { id: "source", label: "Campaign source", type: "code" },
        { id: "product_interest", label: "Product interest", type: "code" },
        { id: "age", label: "Age", type: "number", pii: true },
        { id: "survey_life_event", label: "Life event", type: "code" },
        { id: "consent_active", label: "Consent (one flag)", type: "bool" },
        { id: "consent_timestamp", label: "Consent time", type: "time" },
        { id: "channel_pref", label: "Preferred channel", type: "code" },
      ],
    },
    {
      id: "prefs",
      source: "src-prefs",
      title: "Consent & contact preferences",
      subtitle: "Consent store · per channel",
      icon: "shield",
      fields: [
        { id: "consent_status", label: "Consent per channel", type: "code" },
        { id: "dnd_flag", label: "Do not contact", type: "bool" },
        { id: "updated_at", label: "Last updated", type: "time", state: "unmapped" },
      ],
    },
    {
      id: "campaign",
      source: "src-campaign",
      title: "Adobe Campaign",
      subtitle: "Adobe Campaign · tracking logs",
      icon: "mail",
      fields: [
        { id: "open_time", label: "Email opened", type: "time" },
        { id: "click_url", label: "Link clicked", type: "url" },
        { id: "unsubscribe", label: "Unsubscribed", type: "time" },
      ],
    },
    {
      id: "messaging",
      source: "src-messaging",
      title: "SMS / WhatsApp provider",
      subtitle: "Provider · receipts and replies",
      icon: "sms",
      fields: [
        { id: "delivery_status", label: "Delivery status", type: "code" },
        { id: "reply_keyword", label: "Reply keyword", type: "text", state: "unmapped" },
      ],
    },
  ],

  transforms: [
    { id: "T-PHONE", title: "Normalise phone to E.164", rule: "Add +91 and remove spaces" },
    { id: "T-IDENTITY", title: "Match identity", rule: "Same phone or email = one lead" },
    { id: "T-CONSENT", title: "Consent per channel", rule: "Consent and do-not-contact checked per channel" },
    { id: "T-SEGMENT", title: "Segment by journey", rule: "Survey answers + age → 1 journey" },
    { id: "T-PRIORITY", title: "Priority rules", rule: "Opens, clicks and replies raise the score" },
    { id: "T-CAMPAIGN", title: "Map campaign source", rule: "Source code → campaign" },
  ],

  targets: [
    {
      id: "lead",
      title: "Lead",
      tech: "lead",
      icon: "user",
      fields: [
        { id: "lead_id", label: "Lead ID", type: "id" },
        { id: "full_name", label: "Full name", type: "text", pii: true },
        { id: "email", label: "Email", type: "email", pii: true },
        { id: "phone_e164", label: "Phone (E.164)", type: "phone", pii: true, required: true },
        { id: "product_interest", label: "Product interest", type: "code" },
        { id: "age", label: "Age", type: "number", pii: true },
        { id: "preferred_channel", label: "Preferred channel", type: "code" },
        { id: "language", label: "Language", type: "code", state: "none" },
        { id: "source_code", label: "Campaign", type: "code" },
        { id: "created_at", label: "Created", type: "time", state: "none" },
      ],
    },
    {
      id: "consent",
      title: "Consent",
      tech: "consent",
      icon: "shield",
      fields: [
        { id: "consent_id", label: "Consent ID", type: "id", state: "none" },
        { id: "lead_id", label: "Lead", type: "id", state: "none" },
        { id: "email_consent", label: "Email consent", type: "bool", required: true },
        { id: "sms_consent", label: "SMS consent", type: "bool", required: true },
        {
          id: "whatsapp_template_consent",
          label: "WhatsApp consent",
          type: "bool",
          required: true,
          state: "none",
        },
        { id: "dnd", label: "Do not contact", type: "bool", required: true },
        { id: "recorded_at", label: "Recorded", type: "time" },
        { id: "withdrawn_at", label: "Withdrawn", type: "time" },
      ],
    },
    {
      id: "journey_assignment",
      title: "Journey assignment",
      tech: "journey_assignment",
      icon: "route",
      fields: [
        { id: "assignment_id", label: "Assignment ID", type: "id", state: "none" },
        { id: "lead_id", label: "Lead", type: "id", state: "none" },
        { id: "journey", label: "Journey", type: "code", state: "rule" },
        { id: "life_event", label: "Life event", type: "code" },
      ],
    },
    {
      id: "message_event",
      title: "Message event",
      tech: "message_event",
      icon: "message",
      fields: [
        { id: "event_id", label: "Event ID", type: "id", state: "none" },
        { id: "lead_id", label: "Lead", type: "id", state: "none" },
        { id: "channel", label: "Channel", type: "code", state: "none" },
        { id: "opened_at", label: "Opened", type: "time" },
        { id: "clicked_url", label: "Link clicked", type: "url" },
        { id: "delivery_status", label: "Delivery status", type: "code" },
      ],
    },
    {
      id: "priority_score",
      title: "Priority score",
      tech: "priority_score",
      icon: "target",
      fields: [
        { id: "score_id", label: "Score ID", type: "id", state: "none" },
        { id: "lead_id", label: "Lead", type: "id", state: "none" },
        { id: "score", label: "Score", type: "int", state: "rule" },
        { id: "opens", label: "Opens", type: "int" },
        { id: "clicks", label: "Clicks", type: "int" },
        { id: "reasons", label: "Reasons", type: "text", state: "none" },
      ],
    },
    {
      id: "campaign",
      title: "Campaign",
      tech: "campaign",
      icon: "megaphone",
      fields: [
        { id: "source_code", label: "Source code", type: "code" },
        { id: "name", label: "Campaign name", type: "text", state: "none" },
      ],
    },
  ],

  /** from is a source field, to a target field, via an optional conversion rule. */
  edges: [
    { id: "MAP-LEAD-ID", from: "web.lead_id", to: "lead.lead_id", status: "confirmed", confidence: 99 },
    { id: "MAP-NAME", from: "web.full_name", to: "lead.full_name", status: "confirmed", confidence: 98 },
    { id: "MAP-EMAIL", from: "web.email", to: "lead.email", via: ["T-IDENTITY"], status: "confirmed", confidence: 98 },
    { id: "MAP-PHONE", from: "web.phone_e164", to: "lead.phone_e164", via: ["T-PHONE"], status: "suggested", confidence: 96 },
    { id: "MAP-SOURCE", from: "web.source", to: "campaign.source_code", via: ["T-CAMPAIGN"], status: "suggested", confidence: 93 },
    { id: "MAP-PRODUCT", from: "web.product_interest", to: "lead.product_interest", status: "suggested", confidence: 91 },
    { id: "MAP-AGE", from: "web.age", to: "lead.age", status: "suggested", confidence: 97 },
    { id: "MAP-LIFE", from: "web.survey_life_event", to: "journey_assignment.life_event", via: ["T-SEGMENT"], status: "suggested", confidence: 94 },
    { id: "MAP-CONSENT", from: "web.consent_active", to: "consent.sms_consent", via: ["T-CONSENT"], status: "conflict", confidence: 0 },
    { id: "MAP-CTIME", from: "web.consent_timestamp", to: "consent.recorded_at", status: "suggested", confidence: 88 },
    { id: "MAP-CHPREF", from: "web.channel_pref", to: "lead.preferred_channel", status: "suggested", confidence: 90 },
    { id: "MAP-PREFS", from: "prefs.consent_status", to: "consent.email_consent", via: ["T-CONSENT"], status: "confirmed", confidence: 97 },
    { id: "MAP-DND", from: "prefs.dnd_flag", to: "consent.dnd", via: ["T-CONSENT"], status: "confirmed", confidence: 98 },
    { id: "MAP-OPEN", from: "campaign.open_time", to: "message_event.opened_at", status: "confirmed", confidence: 99 },
    { id: "MAP-OPEN-S", from: "campaign.open_time", to: "priority_score.opens", via: ["T-PRIORITY"], status: "confirmed", confidence: 95 },
    { id: "MAP-CLICK", from: "campaign.click_url", to: "message_event.clicked_url", status: "confirmed", confidence: 99 },
    { id: "MAP-CLICK-S", from: "campaign.click_url", to: "priority_score.clicks", via: ["T-PRIORITY"], status: "confirmed", confidence: 95 },
    { id: "MAP-UNSUB", from: "campaign.unsubscribe", to: "consent.withdrawn_at", via: ["T-CONSENT"], status: "suggested", confidence: 87 },
    { id: "MAP-DELIVERY", from: "messaging.delivery_status", to: "message_event.delivery_status", status: "suggested", confidence: 92 },
  ],

  /** Fields on either side that still have nowhere to go. */
  tray: {
    unmapped: [
      { ref: "prefs.updated_at", label: "updated_at", system: "Consent & contact preferences" },
      { ref: "messaging.reply_keyword", label: "reply_keyword", system: "SMS / WhatsApp provider" },
    ],
    required: [
      {
        ref: "consent.whatsapp_template_consent",
        label: "WhatsApp consent",
        system: "Consent",
        why: "No form or store records consent for WhatsApp template messages.",
      },
    ],
  },

  /**
   * What a mapping is made of, read when one is selected.
   *
   * A suggestion says why AIAE paired the two fields; a conflict says why it
   * will not settle on one, and what each side does with the value.
   */
  details: {
    "MAP-CONSENT": {
      rationale: "Two sources, one field, different meaning.",
      issue:
        "consent_active is one flag for every channel, but the consent store records SMS consent per channel. Both feed Consent · SMS consent.",
      rule: "Per-channel consent: confirm with Compliance.",
      usedIn: ["consent"],
      codes: [
        ["true (form)", "Only if the store agrees"],
        ["false (form)", "No"],
        ["sms:yes (store)", "Yes"],
        ["sms:no (store)", "No"],
      ],
      samples: [
        ["Ananya Rao · form true, store sms:no", "No SMS"],
        ["Rahul Verma · form true, store sms:yes", "SMS allowed"],
        ["Meera Pillai · form false", "No SMS"],
      ],
      precedence: [
        {
          value: "store",
          label: "Consent store wins",
          help: "Recommended. It records consent per channel.",
        },
        {
          value: "recent",
          label: "Most recent wins",
          help: "Uses whichever was updated last.",
        },
        {
          value: "form",
          label: "Form wins",
          help: "Treats the form flag as consent for every channel.",
        },
      ],
    },
    "MAP-AGE": {
      rationale: "The form asks for age. Segmenting by journey needs it.",
      rule: "Age is personal data: only sales sees it.",
      usedIn: ["capture", "routing"],
      samples: [
        ["27", "27"],
        ["41", "41"],
        ["63", "63"],
      ],
    },
    "MAP-PHONE": {
      rationale: "Mixed formats in the sample; normalising gives one key.",
      rule: "Phone is personal data: only sales sees it.",
      usedIn: ["capture", "handoff"],
      samples: [
        ["98201 23456", "+919820123456"],
        ["+91 99876 54321", "+919987654321"],
        ["9123456780", "+919123456780"],
      ],
    },
    "MAP-EMAIL": {
      rationale: "One of the two identity keys (REQ-01).",
      usedIn: ["capture"],
      samples: [
        ["ananya.rao@example.in", "ananya.rao@example.in"],
        ["rahul.v@example.in", "rahul.v@example.in"],
        ["meera.p@example.in", "meera.p@example.in"],
      ],
    },
    "MAP-LEAD-ID": {
      rationale: "Same name in the form field list.",
      usedIn: ["capture"],
      samples: [
        ["IN-L-20931", "IN-L-20931"],
        ["IN-L-20944", "IN-L-20944"],
        ["IN-L-20957", "IN-L-20957"],
      ],
    },
    "MAP-PREFS": {
      rationale: "Per-channel consent from the consent store.",
      usedIn: ["consent"],
      samples: [
        ["email:yes sms:no", "Email allowed"],
        ["email:yes sms:yes", "Email allowed"],
        ["email:no sms:no", "No email"],
      ],
    },
    "MAP-DND": {
      rationale: "Do-not-contact is checked before every message (REQ-02).",
      usedIn: ["consent"],
      samples: [
        ["false", "Can contact"],
        ["false", "Can contact"],
        ["true", "Do not contact"],
      ],
    },
    "MAP-OPEN-S": {
      rationale: "Opens are a priority score input (REQ-05).",
      usedIn: ["priority"],
      samples: [
        ["3 opens", "+6 points"],
        ["1 open", "+2 points"],
        ["0 opens", "No change"],
      ],
    },
    "MAP-CLICK-S": {
      rationale: "Clicks are a priority score input (REQ-05).",
      usedIn: ["priority"],
      samples: [
        ["/term-plans", "+20 points"],
        ["/health-cover", "+10 points"],
        ["", "No change"],
      ],
    },
    "MAP-UNSUB": {
      rationale: "An email unsubscribe withdraws email consent.",
      usedIn: ["consent"],
      samples: [
        ["", "Not withdrawn"],
        ["2026-09-20 09:15", "Withdrawn 2026-09-20 09:15 IST"],
        ["", "Not withdrawn"],
      ],
    },
    "MAP-SOURCE": {
      rationale: "Values match campaign names in the BRD.",
      usedIn: ["capture"],
      samples: [
        ["term-search", "Term life search"],
        ["health-social", "Health social"],
        ["term-search", "Term life search"],
      ],
    },
    "MAP-LIFE": {
      rationale: "Used by the journey rules.",
      usedIn: ["routing"],
      samples: [
        ["new job", "Young professional"],
        ["marriage", "Life event"],
        ["none", "Default journey"],
      ],
    },
    "MAP-CTIME": {
      rationale: "Consent is given on the form.",
      usedIn: ["consent"],
      samples: [
        ["2026-09-12 11:05", "2026-09-12 11:05 IST"],
        ["2026-09-13 18:40", "2026-09-13 18:40 IST"],
        ["2026-09-14 09:12", "2026-09-14 09:12 IST"],
      ],
    },
    "MAP-DELIVERY": {
      rationale: "Provider delivery receipts.",
      usedIn: ["nurture"],
      samples: [
        ["delivered", "Delivered"],
        ["failed", "Failed"],
        ["delivered", "Delivered"],
      ],
    },
  },

  /** Shown while AIAE matches the two sides together. */
  prepareSteps: [
    { id: "read", label: "Reading the field lists of 4 sources" },
    { id: "compare", label: "Comparing 18 fields with the lead nurturing data model" },
    { id: "codes", label: "Checking codes and types · 1 conflict found" },
    { id: "gaps", label: "Listing fields that still need a source" },
  ],
};

/**
 * The lead end to end: what enters, what the system does with it, where it
 * leaves. The stages run left to right and the lanes say whose the data is —
 * the sources that bring it in, the system that works on it, and the
 * destinations that take it away.
 */
/**
 * Approval G4 ends the data flow. One Business Owner approves how data moves,
 * once the flow agrees with the approved mapping.
 */
const flowGate = {
  code: "G4",
  unlocks: "ER diagram",
  signers: [
    { id: "business", role: "Business Owner", note: "Approves the complete data flow", personId: "dir-001" },
  ],
};

const dataFlow = {
  lanes: [
    { id: "src", label: "Sources" },
    { id: "sys", label: "Lead nurturing system" },
    { id: "dst", label: "Destinations" },
  ],

  stages: [
    {
      id: "capture",
      label: "Capture",
      cards: [
        {
          id: "capture-src",
          lane: "src",
          title: "Web / campaign lead forms",
          body: "Form submissions",
          tone: "data",
          icon: "document",
        },
        {
          id: "capture-sys",
          lane: "sys",
          title: "Capture the lead",
          body: "Phone normalised to E.164 (+91)",
          req: ["REQ-01"],
        },
      ],
      does: "Every form submission becomes a lead with a normalised phone number.",
      reads: ["web.lead_id", "web.full_name", "web.phone_e164", "web.age", "web.source"],
      writes: [
        "lead.lead_id",
        "lead.full_name",
        "lead.phone_e164",
        "lead.age",
        "campaign.source_code",
      ],
      rules: ["Phone numbers are stored in E.164 (+91)"],
      owner: "Arjun Mehta",
      ifFails:
        "The submission is kept and flagged. No lead is created from a phone number that cannot be read.",
    },
    {
      id: "match",
      label: "Match",
      cards: [
        {
          id: "match-sys",
          lane: "sys",
          title: "Check for duplicates",
          body: "Same phone or email = one lead",
          req: ["REQ-01"],
        },
      ],
      does: "Leads with the same phone number or email are kept once.",
      reads: ["web.email", "web.phone_e164"],
      writes: ["lead.email"],
      rules: ["Same phone or email = one lead"],
      owner: "Arjun Mehta",
      ifFails:
        "Both records are kept and sent for review. Nothing is merged on a guess.",
    },
    {
      id: "consent",
      label: "Consent check",
      cards: [
        {
          id: "consent-src",
          lane: "src",
          title: "Consent & contact preferences",
          body: "Per channel · do-not-contact",
          tone: "data",
          icon: "document",
        },
        {
          id: "consent-sys",
          lane: "sys",
          title: "Consent for this channel?",
          body: "Yes → continue · No or do-not-contact → no message",
          tone: "decision",
          icon: "git-branch",
          req: ["REQ-02"],
        },
      ],
      does: "Consent and the do-not-contact list are checked per channel before every message.",
      reads: [
        "web.consent_active",
        "prefs.consent_status",
        "prefs.dnd_flag",
        "campaign.unsubscribe",
      ],
      writes: [
        "consent.email_consent",
        "consent.sms_consent",
        "consent.whatsapp_template_consent",
        "consent.dnd",
        "consent.withdrawn_at",
      ],
      rules: [
        "No contact without consent for that channel",
        "Do-not-contact checked before every message",
      ],
      owner: "Sanjay Kulkarni",
      ifFails:
        "No message is sent. The lead waits until consent for that channel is recorded.",
      edgeLabel: "Consent given",
    },
    {
      id: "routing",
      label: "Journey",
      cards: [
        {
          id: "routing-sys",
          lane: "sys",
          title: "Segment by journey",
          body: "Survey answers and age",
          req: ["REQ-03"],
        },
      ],
      does: "Each lead joins one journey based on survey answers and age.",
      reads: ["web.survey_life_event", "lead.age"],
      writes: ["journey_assignment.life_event"],
      rules: ["Each lead lands in exactly one journey"],
      owner: "Kavya Reddy",
      ifFails: "The lead stays unassigned and is not contacted.",
    },
    {
      id: "nurture",
      label: "Nurture",
      cards: [
        {
          id: "nurture-sys",
          lane: "sys",
          title: "Send approved messages",
          body: "09:00–21:00 IST (proposed) · up to 3 follow-ups",
          req: ["REQ-04", "REQ-06"],
        },
        {
          id: "nurture-dst-1",
          lane: "dst",
          title: "Adobe Campaign",
          body: "Email",
          tone: "system",
          icon: "plug",
        },
        {
          id: "nurture-dst-2",
          lane: "dst",
          title: "SMS / WhatsApp provider",
          body: "Template messages only",
          tone: "system",
          icon: "plug",
        },
      ],
      does: "Approved templates go out in the lead’s language, inside the contact window.",
      reads: [
        "web.channel_pref",
        "campaign.open_time",
        "campaign.click_url",
        "messaging.delivery_status",
      ],
      writes: [
        "lead.preferred_channel",
        "message_event.opened_at",
        "message_event.clicked_url",
        "message_event.delivery_status",
      ],
      rules: [
        "Contact window 09:00–21:00 IST (proposed)",
        "At most 3 follow-ups",
        "WhatsApp: template messages only",
      ],
      owner: "Kavya Reddy",
      ifFails:
        "The message is not sent and the failure is logged. The lead is not retried outside the contact window.",
    },
    {
      id: "priority",
      label: "Priority",
      cards: [
        {
          id: "priority-sys",
          lane: "sys",
          title: "Update the priority score",
          body: "Rule-based; every change is explained",
          req: ["REQ-05"],
        },
      ],
      does: "Opens, clicks and replies raise the priority score (rule-based).",
      reads: [
        "campaign.open_time",
        "campaign.click_url",
        "messaging.reply_keyword",
      ],
      writes: ["priority_score.opens", "priority_score.clicks"],
      rules: ["Every score change lists its events"],
      owner: "Arjun Mehta",
      ifFails:
        "The score stays as it was. Nobody is handed to sales on a guess.",
    },
    {
      id: "handoff",
      label: "Handoff",
      cards: [
        {
          id: "handoff-sys",
          lane: "sys",
          title: "Hand off to sales at 80+",
          body: "Summary with the score reasons",
          req: ["REQ-05"],
        },
        {
          id: "handoff-dst",
          lane: "dst",
          title: "Sales destination",
          body: "Salesforce · consultation queue",
          tone: "system",
          icon: "plug",
        },
      ],
      does: "Leads at 80+ go to sales with a summary and the reasons for their score.",
      reads: ["lead.full_name", "lead.product_interest", "priority_score.score"],
      writes: ["sales_handoff.summary"],
      rules: ["Priority 80+ goes to sales the same day"],
      owner: "Ananya Das",
      ifFails:
        "The lead stays in nurture and the failure is logged. Sales is not told about a lead that did not arrive.",
    },
  ],

  everyStep:
    "Every message, hold and handoff is logged with its rule and version.",

  prepareSteps: [
    { id: "ingress", label: "Reading capture and match contracts" },
    { id: "gates", label: "Tracing consent gates · 1 rule needs a decision" },
    { id: "journeys", label: "Following nurture journeys and cadence" },
    { id: "handoff", label: "Checking the handoff to sales" },
  ],
};

/**
 * How the lanes join up, worked out from the stages so the links follow the
 * cards: a source feeds the step in its column, the step carries on to the next
 * one, and anything it hands off leaves from there.
 */
const dataFlowGraph = (() => {
  const cards = dataFlow.stages.flatMap((stage, index) =>
    stage.cards.map((card) => ({ ...card, stage: stage.id, number: index + 1 })),
  );
  const byId = Object.fromEntries(cards.map((card) => [card.id, card]));
  const edges = [];

  let previousStep = null;

  dataFlow.stages.forEach((stage) => {
    const inLane = (lane) => stage.cards.filter((card) => card.lane === lane);
    const [step] = inLane("sys");

    inLane("src").forEach((source) => {
      if (step) edges.push({ from: source.id, to: step.id, kind: "data" });
    });

    if (step && previousStep) {
      edges.push({
        from: previousStep.id,
        to: step.id,
        kind: "control",
        label: stage.edgeLabel ?? "",
      });
    }

    inLane("dst").forEach((destination) => {
      if (step) edges.push({ from: step.id, to: destination.id, kind: "data" });
    });

    if (step) previousStep = step;
  });

  return { cards, edges, byId };
})();

/**
 * The relational side of the design: seven tables, what keys them, and what
 * they point at. Read alongside the field mapping — this is where a field that
 * had no source gets settled by a rule instead, so every column here says where
 * it comes from.
 */
/**
 * Approval G5 ends database design. The Data Owner approves the data
 * structure once the data flow and field provenance checks are complete.
 */
const modelGate = {
  code: "G5",
  unlocks: "Solution Design",
  /** Who confirms the protection items. */
  compliance: { name: "Sanjay Kulkarni", role: "Compliance Officer" },
  signers: [
    { id: "data", role: "Data Owner", note: "Owns what the data means", personId: "dir-002" },
  ],
};

const dataModel = {
  entities: [
    {
      id: "lead",
      title: "Lead",
      icon: "user",
      fields: [
        { id: "lead_id", label: "Lead ID", type: "id", pk: true, from: "system" },
        { id: "full_name", label: "Full name", type: "text", pii: true },
        { id: "email", label: "Email", type: "email", pii: true },
        { id: "phone_e164", label: "Phone (E.164)", type: "phone", pii: true, required: true },
        { id: "product_interest", label: "Product interest", type: "code" },
        { id: "age", label: "Age", type: "number", pii: true },
        { id: "preferred_channel", label: "Preferred channel", type: "code" },
        { id: "language", label: "Language", type: "code", rule: "REQ-06" },
        { id: "source_code", label: "Campaign", type: "code", fk: "campaign.source_code" },
        { id: "created_at", label: "Created", type: "time", from: "system" },
      ],
    },
    {
      id: "consent",
      title: "Consent",
      icon: "shield",
      fields: [
        { id: "consent_id", label: "Consent ID", type: "id", pk: true, from: "system" },
        { id: "lead_id", label: "Lead", type: "id", fk: "lead.lead_id", from: "system" },
        { id: "email_consent", label: "Email consent", type: "bool", required: true },
        { id: "sms_consent", label: "SMS consent", type: "bool", required: true },
        {
          id: "whatsapp_template_consent",
          label: "WhatsApp consent",
          type: "bool",
          required: true,
          gap: true,
        },
        { id: "dnd", label: "Do not contact", type: "bool", required: true },
        { id: "recorded_at", label: "Recorded", type: "time" },
        { id: "withdrawn_at", label: "Withdrawn", type: "time" },
      ],
    },
    {
      id: "journey_assignment",
      title: "Journey assignment",
      icon: "route",
      fields: [
        { id: "assignment_id", label: "Assignment ID", type: "id", pk: true, from: "system" },
        { id: "lead_id", label: "Lead", type: "id", fk: "lead.lead_id", from: "system" },
        { id: "journey", label: "Journey", type: "code", rule: "REQ-03" },
        { id: "life_event", label: "Life event", type: "code" },
      ],
    },
    {
      id: "message_event",
      title: "Message event",
      icon: "message",
      fields: [
        { id: "event_id", label: "Event ID", type: "id", pk: true, from: "system" },
        { id: "lead_id", label: "Lead", type: "id", fk: "lead.lead_id", from: "system" },
        { id: "channel", label: "Channel", type: "code", from: "system" },
        { id: "opened_at", label: "Opened", type: "time" },
        { id: "clicked_url", label: "Link clicked", type: "url" },
        { id: "delivery_status", label: "Delivery status", type: "code" },
      ],
    },
    {
      id: "priority_score",
      title: "Priority score",
      icon: "target",
      fields: [
        { id: "score_id", label: "Score ID", type: "id", pk: true, from: "system" },
        { id: "lead_id", label: "Lead", type: "id", fk: "lead.lead_id", from: "system" },
        { id: "score", label: "Score", type: "int", rule: "REQ-05" },
        { id: "opens", label: "Opens", type: "int" },
        { id: "clicks", label: "Clicks", type: "int" },
        { id: "reasons", label: "Reasons", type: "text", rule: "REQ-05" },
      ],
    },
    {
      id: "sales_handoff",
      title: "Sales handoff",
      icon: "handoff",
      fields: [
        { id: "handoff_id", label: "Handoff ID", type: "id", pk: true, from: "system" },
        { id: "lead_id", label: "Lead", type: "id", fk: "lead.lead_id", from: "system" },
        { id: "summary", label: "Handoff summary", type: "text", rule: "REQ-05" },
        { id: "destination", label: "Sales destination", type: "text", from: "system" },
        { id: "sent_at", label: "Sent", type: "time", from: "system" },
      ],
    },
    {
      id: "campaign",
      title: "Campaign",
      icon: "megaphone",
      fields: [
        { id: "source_code", label: "Source code", type: "code", pk: true },
        { id: "name", label: "Campaign name", type: "text", reference: true },
      ],
    },
  ],

  relations: [
    {
      from: "lead.source_code",
      to: "campaign.source_code",
      card: "many-one",
      label: "One campaign brings in many leads",
    },
    {
      from: "consent.lead_id",
      to: "lead.lead_id",
      card: "many-one",
      label: "One lead has a consent record per channel",
    },
    {
      from: "journey_assignment.lead_id",
      to: "lead.lead_id",
      card: "many-one",
      label: "One lead has one current journey, with its history",
    },
    {
      from: "message_event.lead_id",
      to: "lead.lead_id",
      card: "many-one",
      label: "One lead has many message events",
    },
    {
      from: "priority_score.lead_id",
      to: "lead.lead_id",
      card: "zero-one",
      label: "One lead has at most one current priority score",
    },
    {
      from: "sales_handoff.lead_id",
      to: "lead.lead_id",
      card: "many-one",
      label: "One lead can be handed to sales more than once",
    },
  ],

  protection: [
    {
      id: "PR-1",
      title: "India data protection rules",
      detail:
        "Personal data is handled under India data protection rules (DPDP Act 2023).",
      icon: "shield",
    },
    {
      id: "PR-2",
      title: "Data stays in the India instance",
      detail: "Lead records are stored and processed only in the India AIAE instance.",
      icon: "globe",
    },
    {
      id: "PR-3",
      title: "Consent recorded per channel",
      detail:
        "Email, SMS and WhatsApp consent are stored separately, with the time each was given.",
      icon: "shield",
    },
    {
      id: "PR-4",
      title: "Retention",
      detail:
        "Lead and consent records are kept for 3 years after the last activity (proposed).",
      icon: "clock",
    },
    {
      id: "PR-5",
      title: "Masking in reports",
      detail:
        "Names, emails and phone numbers are masked in campaign reports.",
      icon: "mask",
    },
    {
      id: "PR-6",
      title: "Who sees phone numbers",
      detail:
        "Only the assigned sales person and the system team see phone numbers.",
      icon: "people",
    },
  ],

  complianceNote:
    "Confirm each item with Compliance (Sanjay Kulkarni) before the demonstration.",

  prepareSteps: [
    { id: "schema", label: "Compiling canonical entity structures" },
    { id: "keys", label: "Establishing foreign keys and relational cardinality" },
    { id: "provenance", label: "Tracing field-level provenance and source linkages" },
    { id: "protection", label: "Applying data protection and retention policies" },
  ],
};

/**
 * The Design stage: the same lead, now as parts and the lines between them.
 *
 * Three views of one architecture — the application itself, what it runs on,
 * and what AIAE does inside it. Each is a set of tiers with the components that
 * live in them and what passes between them.
 */
const architecture = {
  version: "v1",
  region: "India instance",
  decisions: 5,

  views: [
    {
      id: "system",
      title: "System architecture",
      blurb: "Application flow, integrations, data, controls, and AI delivery",
      summary:
        "Channel intake, deduplication, consent verification, journey routing, cadence scheduling, scoring rules, and advisor handoff.",
      bands: [
        { label: "Channel & Customer Intake Tier · Real-Time Lead Ingestion", x: 16, y: 16, w: 1148, h: 156 },
        { label: "Core Business Logic & Nurturing Engine · Rules, Consent & Scoring", x: 16, y: 190, w: 1148, h: 285 },
        { label: "Data Stores & Downstream Enterprise Integrations · India Instance", x: 16, y: 495, w: 1148, h: 165 },
      ],

      tiers: [
        {
          label: "Channel & Customer Intake Tier · Real-Time Lead Ingestion",
          nodes: [
            {
              id: "signupform",
              w: 230,
              x: 40,
              y: 44,
              title: "Lead form",
              sub: "English and Hindi",
              badge: "Web Forms",
              reqs: ["REQ-01", "REQ-06"],
              icon: "device",
            },
            {
              id: "messaging",
              w: 220,
              x: 315,
              y: 44,
              title: "SMS / WhatsApp Gateway",
              sub: "Multi-channel outbound & templates",
              badge: "WhatsApp / SMS",
              reqs: ["REQ-02", "REQ-06"],
              icon: "chat",
            },
            {
              id: "ingest",
              w: 230,
              x: 580,
              y: 44,
              title: "Lead capture",
              sub: "Web and campaign forms",
              badge: "Phone E.164",
              reqs: ["REQ-01"],
              icon: "upload",
            },
            {
              id: "identity",
              w: 230,
              x: 855,
              y: 44,
              title: "Duplicate check",
              sub: "phone_e164 or email",
              badge: "Deduplication",
              reqs: ["REQ-01"],
              icon: "users",
            },
            {
              id: "consent",
              w: 230,
              x: 40,
              y: 218,
              title: "Consent + do-not-contact",
              sub: "Per channel",
              badge: "Per Channel",
              reqs: ["REQ-02"],
              icon: "shield",
            },
            {
              id: "router",
              w: 220,
              x: 315,
              y: 218,
              title: "Journey segmenter",
              sub: "4 journeys",
              badge: "4 Journeys",
              reqs: ["REQ-03"],
              icon: "route",
            },
            {
              id: "cadence",
              w: 230,
              x: 580,
              y: 218,
              title: "Contact scheduler",
              sub: "09:00–21:00 IST window",
              badge: "09:00-21:00 IST",
              reqs: ["REQ-04", "REQ-06"],
              icon: "clock",
            },
            {
              id: "advisorapp",
              w: 230,
              x: 855,
              y: 218,
              title: "Sales web app",
              sub: "Lead queue and profile",
              badge: "MetLife SSO",
              reqs: ["REQ-05"],
              icon: "computer",
            },
            {
              id: "priority",
              w: 220,
              x: 315,
              y: 350,
              title: "Priority rules",
              sub: "Priority score (rule-based)",
              badge: "Rule-Based",
              reqs: ["REQ-05"],
              icon: "target",
            },
            {
              id: "handoff",
              w: 230,
              x: 580,
              y: 350,
              title: "Sales handoff",
              sub: "Score 80+",
              badge: "Score 80+",
              reqs: ["REQ-05"],
              icon: "arrow",
            },
            {
              id: "leaddb",
              w: 205,
              x: 40,
              y: 525,
              title: "Lead store",
              sub: "Lead, consent, journey",
              badge: "Encrypted",
              reqs: ["REQ-01"],
              icon: "database",
            },
            {
              id: "consentstore",
              w: 200,
              x: 265,
              y: 525,
              title: "Consent & Contact Preferences",
              sub: "Per-channel consent records",
              badge: "Audit Trail",
              reqs: ["REQ-02"],
              icon: "shield",
            },
            {
              id: "decisionlog",
              w: 200,
              x: 485,
              y: 525,
              title: "Decision log",
              sub: "Rule + version",
              badge: "Immutable",
              reqs: ["REQ-02"],
              icon: "document",
            },
            {
              id: "campaign",
              w: 215,
              x: 705,
              y: 525,
              title: "Adobe Campaign",
              sub: "Email",
              badge: "Adobe",
              reqs: ["REQ-04"],
              icon: "mail",
            },
            {
              id: "salesforce",
              w: 205,
              x: 940,
              y: 525,
              title: "Salesforce",
              sub: "Sales destination",
              badge: "Sales CRM",
              reqs: ["REQ-05"],
              icon: "arrow",
            },
          ],
          edges: [
            ["signupform", "messaging", "right", "left", "Form Post", "default"],
            ["messaging", "ingest", "right", "left", "Inbound Webhook", "control"],
            ["ingest", "identity", "right", "left", "Normalised Lead", "control"],
            ["identity", "advisorapp", "bottom", "top", "Identity Matched", "default"],
            ["signupform", "consent", "bottom", "top", "Opt-in Payloads", "control"],
            ["consent", "router", "right", "left", "Consent Verified", "control"],
            ["router", "cadence", "right", "left", "Assigned Journey", "control"],
            ["router", "priority", "bottom", "top", "Interaction Signals", "default"],
            ["priority", "handoff", "right", "left", "Score >= 80 Trigger", "control"],
            ["handoff", "advisorapp", "right", "left", "Queue Allocation", "control"],
            ["consent", "leaddb", "bottom", "top", "Customer State", "data"],
            ["consent", "consentstore", "bottom", "top", "Tamper-Ev Consent", "data"],
            ["priority", "decisionlog", "bottom", "top", "Explainable Score", "data"],
            ["cadence", "campaign", "bottom", "top", "Bilingual Nurture", "default"],
            ["handoff", "salesforce", "bottom", "top", "Ready Handoff", "control"],
          ],
        },
      ],
    },

    {
      id: "infrastructure",
      title: "Infrastructure architecture",
      blurb:
        "Azure services, hosting, deployment, security, and monitoring",
      summary:
        "Edge and security perimeter, private networking, container hosting, encrypted data stores, and enterprise observability.",
      bands: [
        { label: "Edge & Security Perimeter · Central India (Pune)", x: 16, y: 16, w: 1148, h: 156 },
        { label: "Virtual Network (VNet Central India 10.2.0.0/16 · Private Subnets)", x: 16, y: 190, w: 1148, h: 285 },
        { label: "External Connected Systems & Enterprise Observability", x: 16, y: 495, w: 1148, h: 165 },
      ],

      tiers: [
        {
          label: "Edge & Security Perimeter · Central India (Pune)",
          nodes: [
            {
              id: "az-appgw",
              w: 230,
              x: 40,
              y: 44,
              title: "Azure Application Gateway",
              sub: "WAF v2 · SSL termination",
              badge: "Edge Gateway",
              reqs: ["REQ-01"],
              icon: "shield",
            },
            {
              id: "az-dns",
              w: 220,
              x: 315,
              y: 44,
              title: "Azure Private DNS",
              sub: "Private link resolution",
              badge: "Private Link",
              reqs: ["REQ-01"],
              icon: "globe",
            },
            {
              id: "az-entra",
              w: 230,
              x: 580,
              y: 44,
              title: "Microsoft Entra ID (SSO)",
              sub: "Enterprise SSO · MFA · RBAC",
              badge: "Identity & SSO",
              reqs: ["REQ-05"],
              icon: "lock",
            },
            {
              id: "az-keyvault",
              w: 230,
              x: 855,
              y: 44,
              title: "Azure Key Vault (HSM)",
              sub: "Keys & connection secrets",
              badge: "HSM Secrets",
              reqs: ["REQ-02"],
              icon: "key",
            },
            {
              id: "az-aca",
              w: 230,
              x: 40,
              y: 218,
              title: "Azure Container Apps",
              sub: "Ingest API & journey services",
              reqs: ["REQ-01", "REQ-02"],
              icon: "server",
            },
            {
              id: "az-servicebus",
              w: 220,
              x: 315,
              y: 218,
              title: "Azure Service Bus",
              sub: "Async queues & pub/sub",
              reqs: ["REQ-04"],
              icon: "queue",
            },
            {
              id: "az-func",
              w: 230,
              x: 580,
              y: 218,
              title: "Azure Functions",
              sub: "Cadence scheduler & triggers",
              reqs: ["REQ-04", "REQ-06"],
              icon: "clock",
            },
            {
              id: "az-redis",
              w: 230,
              x: 855,
              y: 218,
              title: "Azure Cache (Redis)",
              sub: "Dedupe locks & rate limits",
              reqs: ["REQ-01"],
              icon: "database",
            },
            {
              id: "az-sql",
              w: 235,
              x: 175,
              y: 350,
              title: "Azure SQL Database",
              sub: "Lead, consent & journey store",
              badge: "Encrypted",
              reqs: ["REQ-01", "REQ-02"],
              icon: "database",
            },
            {
              id: "az-blob",
              w: 235,
              x: 450,
              y: 350,
              title: "Azure Blob Storage",
              sub: "Document context & audit store",
              badge: "Immutable",
              reqs: ["REQ-08"],
              icon: "document",
            },
            {
              id: "az-cosmos",
              w: 235,
              x: 725,
              y: 350,
              title: "Azure Cosmos DB",
              sub: "Session state & interactions",
              reqs: ["REQ-08"],
              icon: "database",
            },
            {
              id: "ext-sf",
              w: 205,
              x: 40,
              y: 525,
              title: "Salesforce CRM",
              sub: "Sales destination queue",
              reqs: ["REQ-05"],
              icon: "arrow",
            },
            {
              id: "ext-adobe",
              w: 200,
              x: 265,
              y: 525,
              title: "Adobe Campaign",
              sub: "Email & event webhooks",
              reqs: ["REQ-04"],
              icon: "mail",
            },
            {
              id: "ext-wa",
              w: 200,
              x: 485,
              y: 525,
              title: "WhatsApp / SMS Gateway",
              sub: "Template messages only",
              reqs: ["REQ-02", "REQ-06"],
              icon: "chat",
            },
            {
              id: "az-monitor",
              w: 215,
              x: 705,
              y: 525,
              title: "Azure Monitor & APM",
              sub: "Tracing · APM · SLA alerts",
              reqs: ["REQ-08"],
              icon: "chart",
            },
            {
              id: "az-loganalytics",
              w: 205,
              x: 940,
              y: 525,
              title: "Azure Log Analytics",
              sub: "Audit workspace & decision logs",
              reqs: ["REQ-08"],
              icon: "document",
            },
          ],
          edges: [
            ["az-appgw", "az-aca", "bottom", "top", "WAF Filtered HTTPS", "control"],
            ["az-entra", "az-func", "bottom", "top", "OAuth 2.0 / SSO", "default"],
            ["az-keyvault", "az-redis", "bottom", "top", "CMEK Secrets", "data"],
            ["az-aca", "az-servicebus", "right", "left", "Async Queue", "default"],
            ["az-servicebus", "az-func", "right", "left", "Worker Triggers", "control"],
            ["az-func", "az-redis", "right", "left", "Dedupe Locks", "data"],
            ["az-aca", "az-sql", "bottom", "top", "Private Link · TDS", "data"],
            ["az-func", "az-blob", "bottom", "top", "Audit Archive", "data"],
            ["az-aca", "ext-sf", "bottom", "top", "Score 80+ Handoff", "control"],
            ["az-func", "ext-adobe", "bottom", "top", "mTLS Outbound", "default"],
            ["az-func", "ext-wa", "bottom", "top", "09:00-21:00 IST", "default"],
            ["az-cosmos", "az-monitor", "bottom", "top", "APM Metrics", "data"],
            ["az-redis", "az-loganalytics", "bottom", "top", "Append-Only Ledger", "data"],
          ],
        },
      ],
    },

    {
      id: "ai",
      title: "AI architecture",
      blurb: "MetIQ, LangGraph, RAG pipeline, safety, and observability",
      summary:
        "How AIAE reasons over the approved work, what it is allowed to see, and how every decision is traced.",
      bands: [
        { label: "Lead & Advisor Experience Tier", x: 16, y: 16, w: 1148, h: 156 },
        { label: "Reasoning, Multi-Agent Orchestration & Knowledge (MetIQ)", x: 16, y: 190, w: 1148, h: 285 },
        { label: "AI Governance, Observability & Human-in-the-Loop Gate", x: 16, y: 495, w: 1148, h: 165 },
      ],

      tiers: [
        {
          label: "Lead & Advisor Experience Tier",
          nodes: [
            {
              id: "ai-intake",
              w: 230,
              x: 40,
              y: 44,
              title: "Inbound Lead Context",
              sub: "Intake forms, clicks & interactions",
              reqs: ["REQ-01"],
              icon: "device",
            },
            {
              id: "ai-safety",
              w: 230,
              x: 315,
              y: 44,
              title: "Azure AI Content Safety",
              sub: "Prompt defense & moderation",
              badge: "Safety Filter",
              reqs: ["REQ-02"],
              icon: "shield",
            },
            {
              id: "ai-pii",
              w: 230,
              x: 580,
              y: 44,
              title: "PII Redaction Engine",
              sub: "DPDP masking & tokenization",
              badge: "DPDP Masking",
              reqs: ["REQ-02"],
              icon: "lock",
            },
            {
              id: "ai-copilot",
              w: 230,
              x: 855,
              y: 44,
              title: "Advisor Copilot UI",
              sub: "Lead 360 summary & guidance",
              badge: "Advisor UI",
              reqs: ["REQ-05"],
              icon: "computer",
            },
            {
              id: "ai-langgraph",
              w: 230,
              x: 40,
              y: 218,
              title: "LangGraph Agent Orchestrator",
              sub: "Multi-agent state workflow",
              reqs: ["REQ-03"],
              icon: "route",
            },
            {
              id: "ai-metiq",
              w: 230,
              x: 315,
              y: 218,
              title: "MetIQ LLM Engine",
              sub: "Private enterprise LLM",
              badge: "MetIQ",
              reqs: ["REQ-06"],
              icon: "sparkles",
            },
            {
              id: "ai-rag",
              w: 230,
              x: 580,
              y: 218,
              title: "RAG Context Retriever",
              sub: "Hybrid semantic & lexical search",
              reqs: ["REQ-06"],
              icon: "document",
            },
            {
              id: "ai-vector",
              w: 230,
              x: 855,
              y: 218,
              title: "Azure AI Search (Vectors)",
              sub: "Embeddings & semantic index",
              reqs: ["REQ-03"],
              icon: "database",
            },
            {
              id: "ai-scoring",
              w: 235,
              x: 175,
              y: 350,
              title: "Explainable Scoring Agent",
              sub: "Rule + behavioral score (80+)",
              reqs: ["REQ-05"],
              icon: "target",
            },
            {
              id: "ai-bilingual",
              w: 235,
              x: 450,
              y: 350,
              title: "Bilingual Personalizer",
              sub: "English & Hindi adaptation",
              reqs: ["REQ-06"],
              icon: "chat",
            },
            {
              id: "ai-corpus",
              w: 235,
              x: 725,
              y: 350,
              title: "Approved Evidence Store",
              sub: "Grounding corpus",
              badge: "Grounded",
              reqs: ["REQ-06"],
              icon: "document",
            },
            {
              id: "ai-hitl",
              w: 260,
              x: 120,
              y: 525,
              title: "Human-in-the-Loop Gate",
              sub: "Advisor sign-off before action",
              reqs: ["REQ-05"],
              icon: "users",
            },
            {
              id: "ai-langsmith",
              w: 260,
              x: 440,
              y: 525,
              title: "LangSmith Tracing",
              sub: "Tokens, latency & evaluation",
              reqs: ["REQ-08"],
              icon: "chart",
            },
            {
              id: "ai-audit",
              w: 260,
              x: 760,
              y: 525,
              title: "AI Decision Audit Trail",
              sub: "Linked to model & version",
              reqs: ["REQ-08"],
              icon: "document",
            },
          ],
          edges: [
            ["ai-intake", "ai-safety", "right", "left", "Raw Context", "control"],
            ["ai-safety", "ai-pii", "right", "left", "Screened", "control"],
            ["ai-pii", "ai-langgraph", "bottom", "top", "Masked Context", "default"],
            ["ai-langgraph", "ai-metiq", "right", "left", "Private Link", "control"],
            ["ai-metiq", "ai-rag", "right", "left", "Context Fetch", "data"],
            ["ai-rag", "ai-vector", "right", "left", "Semantic Query", "data"],
            ["ai-rag", "ai-corpus", "bottom", "top", "Grounding Evidence", "data"],
            ["ai-langgraph", "ai-scoring", "bottom", "top", "Engagement Signals", "default"],
            ["ai-metiq", "ai-bilingual", "bottom", "top", "Template Prompt", "default"],
            ["ai-scoring", "ai-hitl", "bottom", "top", "Score 80+ Gate", "control"],
            ["ai-hitl", "ai-copilot", "bottom", "top", "Advisor Summary", "control"],
            ["ai-bilingual", "ai-langsmith", "bottom", "top", "Step Traces", "data"],
            ["ai-corpus", "ai-audit", "bottom", "top", "Model Version Hash", "data"],
          ],
        },
      ],
    },
  ],

  prepareSteps: [
    { id: "requirements", label: "Reading 6 approved requirements" },
    { id: "parts", label: "Choosing system parts" },
    { id: "flow", label: "Mapping the lead flow" },
    { id: "controls", label: "Applying consent and contact-window controls" },
    { id: "diagram", label: "Drawing the diagram" },
  ],
};

/**
 * What a component is for, read when one is opened on the diagram.
 *
 * The same sentence the architecture was drawn from: what the part does, which
 * requirements it carries, the data it touches, and the controls it holds
 * itself to. Anything still open is listed with the part.
 */
const componentDetail = {
  reqTitles: {
    "REQ-01": "Capture leads without duplicates",
    "REQ-02": "Check consent before every message",
    "REQ-03": "Route each lead to one journey",
    "REQ-04": "Respect contact times and follow-up limits",
    "REQ-05": "Send qualified leads to sales",
    "REQ-06": "Use approved messages in the preferred language",
    "REQ-08": "Keep an explainable audit trail"
  },
  parts: {
  "signupform": {
    what: "Customer form with a consent choice per channel.",
    data: ["Lead", "Consent"],
    controls: ["Per-channel consent", "unticked by default"],
    questions: [],
  },
  "messaging": {
    what: "Sends approved SMS and WhatsApp template messages in compliance with regulations and quiet hours.",
    data: ["Message event", "Delivery receipts"],
    controls: ["Template messages only", "Quiet hours 09:00-21:00 IST"],
    questions: [],
  },
  "ingest": {
    what: "Receives leads from web and campaign forms and normalises phone numbers to phone_e164.",
    data: ["lead_id", "phone_e164", "email"],
    controls: ["Synthetic data only in the development environment"],
    questions: [],
  },
  "identity": {
    what: "Keeps one lead per person, matching on phone_e164 or email.",
    data: ["Lead"],
    controls: ["Both sources recorded"],
    questions: [],
  },
  "consent": {
    what: "Checks consent per channel (email, SMS, WhatsApp) and the do-not-contact list before every message.",
    data: ["Consent", "consent_active", "channel_pref"],
    controls: ["Checked before every send", "Opt-out stops that channel at once"],
    questions: ["Confirm the do-not-contact source with Compliance."],
  },
  "router": {
    what: "Places each lead in young professional, life event, senior or dormant revival.",
    data: ["Journey assignment", "survey_life_event"],
    controls: ["One journey per lead"],
    questions: [],
  },
  "cadence": {
    what: "Sends inside the 09:00–21:00 IST window (proposed), at most 3 follow-ups, in the lead\\'s preferred language.",
    data: ["Message event"],
    controls: ["Contact window 09:00–21:00 IST (proposed)", "At most 3 follow-ups", "English or Hindi templates"],
    questions: ["Confirm the contact window with Compliance."],
  },
  "advisorapp": {
    what: "Sales staff sign in with MetLife SSO and see leads by priority score.",
    data: ["Lead", "Priority score"],
    controls: ["MetLife SSO"],
    questions: [],
  },
  "priority": {
    what: "Scores replies, clicks and form completions. Every change is explained.",
    data: ["Priority score"],
    controls: ["Rule-based and explainable"],
    questions: [],
  },
  "handoff": {
    what: "Sends ready leads to the sales destination in Salesforce with a summary.",
    data: ["Advisor handoff"],
    controls: ["Threshold 80"],
    questions: ["Which Salesforce queue receives handed-off leads?"],
  },
  "leaddb": {
    what: "Holds leads, consent per channel and journey assignments.",
    data: ["Lead", "Consent"],
    controls: ["Personal data", "Data stays in the India instance"],
    questions: [],
  },
  "consentstore": {
    what: "Central repository of consent timestamps, channel opt-ins, and do-not-contact flags.",
    data: ["consent_active", "consent_timestamp", "channel_pref"],
    controls: ["Checked before every message", "Tamper-evident logs"],
    questions: [],
  },
  "decisionlog": {
    what: "Records every send, hold and handoff decision with its rule and version.",
    data: ["Decision record"],
    controls: ["Kept in the India instance"],
    questions: [],
  },
  "campaign": {
    what: "Sends email and returns events.",
    data: ["Message event"],
    controls: ["Test workspace in the development environment"],
    questions: [],
  },
  "salesforce": {
    what: "Receives ready leads.",
    data: ["Advisor handoff"],
    controls: ["Development environment, POC only"],
    questions: [],
  },
  "az-appgw": {
    what: "Layer 7 load balancer with Web Application Firewall (WAF v2), SSL offloading, and automated threat protection.",
    data: ["HTTPS traffic", "Client IP", "Request headers"],
    controls: ["TLS 1.3 enforced", "DDoS Network Protection enabled", "WAF Prevention mode"],
    questions: [],
  },
  "az-dns": {
    what: "Resolves internal service endpoints within the Central India VNet without exposing any database or messaging IP to the public internet.",
    data: ["Internal DNS records", "Private Link IPs"],
    controls: ["VNet-linked only", "No public resolution"],
    questions: [],
  },
  "az-entra": {
    what: "Enterprise identity provider managing MetLife advisor and manager authentication via SAML/OIDC with conditional access and role-based permissions.",
    data: ["User identity", "Roles", "Session tokens"],
    controls: ["MFA required", "Single Sign-On (SSO)", "Conditional access policies"],
    questions: [],
  },
  "az-keyvault": {
    what: "FIPS 140-2 Level 2 Hardware Security Module (HSM) storing database credentials, external API tokens, and customer-managed encryption keys (CMEK).",
    data: ["Secrets", "Certificates", "Encryption keys"],
    controls: ["Private endpoint only", "Automated key rotation (90 days)", "Audit logging to Log Analytics"],
    questions: [],
  },
  "az-aca": {
    what: "Serverless container platform hosting the Lead Nurturing core APIs, ingestion endpoints, and business logic with auto-scaling from 1 to 10 replicas.",
    data: ["Lead payload", "Consent flags", "Survey data"],
    controls: ["Managed identity authentication", "Internal ingress only via App Gateway", "Runs in Central India"],
    questions: [],
  },
  "az-servicebus": {
    what: "Enterprise message broker with FIFO queues and dead-letter handling ensuring at-least-once delivery for email, SMS, and WhatsApp dispatch jobs.",
    data: ["Message dispatch jobs", "Delivery receipts"],
    controls: ["Encrypted with CMEK", "Dead-letter queue for failed deliveries", "Private Link enabled"],
    questions: [],
  },
  "az-func": {
    what: "Serverless event-driven execution for scheduled cadence dispatches, quiet hours queue flush (09:00 IST), and webhook callbacks.",
    data: ["Cadence events", "Message queue items"],
    controls: ["09:00–21:00 IST window enforcement", "Isolated in private subnet", "Retry with exponential backoff"],
    questions: [],
  },
  "az-redis": {
    what: "In-memory Redis cache for sub-millisecond duplicate lead detection, rate limiting, and ephemeral session tracking.",
    data: ["phone_e164 hash", "Idempotency keys"],
    controls: ["TLS in transit", "No PII stored in plaintext", "Auto-eviction TTL 24h"],
    questions: [],
  },
  "az-sql": {
    what: "Primary relational database storing normalized leads, immutable consent history, and journey state. Resident exclusively in Azure Central India (Pune).",
    data: ["lead_id", "phone_e164", "email", "consent_active", "journey_id"],
    controls: ["Transparent Data Encryption (TDE)", "Dynamic Data Masking for phone/email", "India data residency (DPDP Act)"],
    questions: [],
  },
  "az-blob": {
    what: "Immutable object storage for uploaded requirements, data dictionary specs, campaign brochures, and monthly compliance audit archives.",
    data: ["Uploaded PDFs", "BRD specifications", "System snapshots"],
    controls: ["Immutable WORM policy", "256-bit AES encryption at rest", "Private endpoints only"],
    questions: [],
  },
  "az-cosmos": {
    what: "High-performance document database holding multi-channel customer session state, touchpoint payloads, and real-time interaction ledgers.",
    data: ["Session tokens", "Touchpoint event JSON", "State flags"],
    controls: ["Private Link connected", "Central India region", "Encryption at rest"],
    questions: [],
  },
  "ext-sf": {
    what: "MetLife sales cloud environment receiving prioritized leads with full 8-field customer dossiers and consultation notes within 5 minutes.",
    data: ["Advisor handoff payload", "Lead score", "Survey answers"],
    controls: ["Mutual TLS (mTLS) authentication", "Restricted IP range", "Field-level security"],
    questions: [],
  },
  "ext-adobe": {
    what: "Enterprise marketing automation sending personalized nurture emails and returning delivery, open, click, and unsubscribe events via webhooks.",
    data: ["Email message", "Event tracking IDs"],
    controls: ["DKIM / SPF authentication", "Opt-out webhook synchronization"],
    questions: [],
  },
  "ext-wa": {
    what: "Meta-verified WhatsApp enterprise gateway delivering pre-approved utility and transactional templates in English and Hindi with explicit opt-out.",
    data: ["WhatsApp template payloads", "Read receipts", "STOP opt-out replies"],
    controls: ["Template messages only", "09:00–21:00 IST window", "Instant opt-out processing"],
    questions: [],
  },
  "az-monitor": {
    what: "Application performance monitoring (APM), real-time error tracking, API latency metrics, and SLA breach alert dispatching to operations.",
    data: ["HTTP metrics", "Exception logs", "Latency percentiles"],
    controls: ["No PII in monitoring strings", "Alert rules for 99.9% uptime SLA"],
    questions: [],
  },
  "az-loganalytics": {
    what: "Centralized workspace holding append-only audit records of every lead send, hold, and advisor handoff decision for 7-year regulatory retention.",
    data: ["Decision records", "Audit events", "Access logs"],
    controls: ["Append-only immutable tables", "7-year retention policy for MetLife Compliance"],
    questions: [],
  },
  "ai-intake": {
    what: "Gathers multi-channel customer inputs, life-event indicators, product inquiries, and campaign touchpoint signals for AI context enrichment.",
    data: ["Survey answers", "Interaction history", "Life-stage indicators"],
    controls: ["Encrypted payload", "PII isolation"],
    questions: [],
  },
  "ai-safety": {
    what: "Enterprise guardrail scanning prompts and inputs for prompt-injection attacks, jailbreaks, malicious payloads, and toxic language before reaching the LLM.",
    data: ["Prompt text", "Safety classification scores"],
    controls: ["Zero data retention in safety filter", "Strict threshold blocking"],
    questions: [],
  },
  "ai-pii": {
    what: "Detects and masks sensitive personal identifiers (Aadhaar, PAN, phone, email, full address) into surrogate tokens before external reasoning.",
    data: ["Redacted tokens", "De-identification mapping"],
    controls: ["Runs entirely inside India instance", "DPDP Act compliant"],
    questions: [],
  },
  "ai-copilot": {
    what: "Assists MetLife advisors with AI-generated prospect dossiers, recommended conversation talking points, and tailored policy options.",
    data: ["Lead summary", "Key triggers", "Objection handling notes"],
    controls: ["Advisors see only assigned leads", "MetLife SSO authenticated"],
    questions: [],
  },
  "ai-langgraph": {
    what: "Deterministic state machine directing specialized AI agents (Context Retriever, Scoring Agent, Bilingual Personalizer) through approved verification steps.",
    data: ["Agent state graph", "Step history", "Transition conditions"],
    controls: ["Deterministic transitions", "Human-in-the-loop checkpoints"],
    questions: [],
  },
  "ai-metiq": {
    what: "MetLife\\'s enterprise-approved language model deployed on dedicated private capacity in Azure Central India with zero customer data retention.",
    data: ["Grounded prompt contexts", "Generated drafts"],
    controls: ["Private Endpoint only", "No model training on enterprise data", "Audit logged"],
    questions: [],
  },
  "ai-rag": {
    what: "Fetches approved insurance product terms, regulatory disclaimers, and journey templates matching customer profile and life events.",
    data: ["Retrieved chunk passages", "Similarity scores", "Source document IDs"],
    controls: ["Only approved documentation indexed", "Source citation enforced"],
    questions: [],
  },
  "ai-vector": {
    what: "Vector database storing dense embeddings of MetLife India insurance offerings, customer life-stage taxonomies, and policy benefit guides.",
    data: ["1536-dim vector embeddings", "Metadata filters"],
    controls: ["Private Link enabled", "Central India residency"],
    questions: [],
  },
  "ai-scoring": {
    what: "Evaluates behavioral engagement signals (opens, quote requests, life event milestones) into an explainable 0–100 score with human-readable rationale.",
    data: ["Score factor weights", "Event ledger", "Explanatory bullet points"],
    controls: ["Rule-governed floor/ceiling", "Deterministic 80+ sales trigger"],
    questions: [],
  },
  "ai-bilingual": {
    what: "Adapts pre-approved nurture templates into natural English and Hindi matching the customer\\'s preferred language and detected life stage.",
    data: ["Bilingual template variants", "Tone constraints"],
    controls: ["Approved template boundaries strictly preserved", "No fabricated policy terms"],
    questions: [],
  },
  "ai-corpus": {
    what: "The authoritative repository of verified MetLife insurance rules, underwriting guides, and IRDAI-approved policy disclosures.",
    data: ["Approved policy documents", "IRDAI filing disclaimers"],
    controls: ["Version-controlled", "Legal & Compliance signed-off"],
    questions: [],
  },
  "ai-hitl": {
    what: "Ensures high-intent actions and high-touch outbound consultations require explicit advisor confirmation before dispatching.",
    data: ["Advisor approval timestamp", "Sign-off decision"],
    controls: ["Non-bypassable for high-priority leads"],
    questions: [],
  },
  "ai-langsmith": {
    what: "Comprehensive observability platform capturing prompt tokens, completions, latency, tool calls, and model cost across all agent invocations.",
    data: ["Trace spans", "Latency profiles", "Token counts"],
    controls: ["Redacted traces", "Exported to Azure Log Analytics"],
    questions: [],
  },
  "ai-audit": {
    what: "Permanent audit ledger binding every generated message and scoring decision to the exact model checkpoint, prompt template, and evidence version.",
    data: ["Model hash", "Prompt version ID", "Decision timestamp"],
    controls: ["Immutable ledger", "MetLife AI Governance compliant"],
    questions: [],
  },
  },
};

/**
 * The prototype built from the approved architecture: every screen someone will
 * actually see, grouped by who uses it. Each carries the path it lives at, so
 * the version can be opened as a whole or one screen at a time.
 */
const prototypeScreens = {
  version: "V1",
  groups: [
    { id: "customer", label: "Customer" },
    { id: "advisor", label: "Advisor" },
    { id: "manager", label: "Manager" },
  ],
  screens: [
    {
      id: "signin",
      group: "advisor",
      category: "Security & access",
      title: "Sign in with MetLife SSO",
      path: "/preview/signin",
      about:
        "Single Sign-On (SSO) authentication portal for MetLife sales advisors and managers with role-based access control.",
      frame: "signin",
    },
    {
      id: "campaign-dashboard",
      group: "manager",
      category: "Analytics & ops",
      title: "Campaign dashboard",
      path: "/manager/campaign-dashboard",
      about:
        "Executive operations cockpit tracking conversion velocity, channel efficiency, funnel bottlenecks, and advisor quota metrics.",
      frame: "chart",
    },
    {
      id: "queue",
      group: "advisor",
      category: "Sales workspace",
      title: "Lead queue",
      path: "/advisor/queue",
      about:
        "Prioritized lead distribution workbench with rule-based priority scores, conversion readiness, and response SLAs.",
      frame: "list",
    },
    {
      id: "lead-profile",
      group: "advisor",
      category: "Customer 360",
      title: "Lead profile",
      path: "/advisor/lead-profile",
      about:
        "360-degree customer prospect view with enriched demographic data, life stage triggers, and product affinity indicators.",
      frame: "profile",
    },
    {
      id: "signup",
      group: "customer",
      category: "Customer intake",
      title: "Newsletter & quote sign-up",
      path: "/preview/signup",
      about:
        "Multi-channel lead intake form with mobile consent, life-event questionnaire, and instant insurance quote calculation.",
      frame: "form",
    },
    {
      id: "preferences",
      group: "customer",
      category: "Consent & privacy",
      title: "Email preferences & consent",
      path: "/preview/preferences",
      about:
        "Self-service communication preference center, quiet hours agreement, and opt-in/opt-out granular consents.",
      frame: "toggles",
    },
    {
      id: "thanks",
      group: "customer",
      category: "Customer journey",
      title: "Thank you",
      path: "/preview/thanks",
      about:
        "Personalized post-submission confirmation screen with next-step journey expectations and localized thank-you notes.",
      frame: "thankyou",
    },
    {
      id: "timeline",
      group: "advisor",
      category: "Audit ledger",
      title: "Nurture timeline",
      path: "/advisor/timeline",
      about:
        "Interactive multichannel touchpoint ledger showing email, SMS, and WhatsApp event activity with delivery timestamps.",
      frame: "timeline",
    },
    {
      id: "handoff",
      group: "advisor",
      category: "Sales CRM",
      title: "Advisor handoff",
      path: "/advisor/handoff",
      about:
        "Seamless advisor consultation transfer protocol with CRM auto-sync, warm-transfer notes, and scheduling confirmation.",
      frame: "handoff",
    },
  ],
};

/**
 * What AIAE builds once Design is approved: the tasks that deliver the approved
 * requirements, and the scenarios that prove each one of them.
 *
 * The two are produced together and reviewed together, so they sit in one place
 * — every task carries the requirements it answers and the scenarios that cover
 * it, which is what makes the pair reviewable side by side.
 */
const buildPlan = {
  version: 1,
  estimateDays: 6,

  /** What the plan was made from, so the reviewer can trace it back. */
  inputs: [
    { id: "requirements", label: "Requirements", detail: "Version 1 · 6 requirements" },
    { id: "data", label: "Data design", detail: "Field mapping and database design" },
    { id: "architecture", label: "Architecture", detail: "Version 1" },
    { id: "prototype", label: "Prototype", detail: "Version V1 · 9 screens" },
  ],

  /** The two agents that run in parallel, and the steps each one works through. */
  agents: [
    {
      id: "plan",
      title: "Build plan agent",
      job: "Build plan",
      desc: "Creates tasks, dependencies, owners and estimates for each requirement",
      steps: [
        "Reading 6 approved requirements",
        "Mapping REQ-02 consent to tasks",
        "Ordering work by the lead flow",
        "Estimating 14 tasks across 5 phases",
        "Linking every task to its requirement",
      ],
    },
    {
      id: "tests",
      title: "Test design agent",
      job: "Test scenarios",
      desc: "Creates scenarios for each requirement, with the seven locked case types per scenario",
      steps: [
        "Reading the approved prototype",
        "Drafting contact-window scenario 22:00 IST",
        "Adding do-not-contact cases",
        "Linking scenarios to requirements",
      ],
    },
  ],

  /** The order the work happens in; the tasks sit inside these. */
  phases: [
    {
      n: 1,
      label: "Prepare development environment",
      days: 0.5,
      owner: "AIAE",
      summary: "Isolated environment, synthetic leads, safety rules",
    },
    {
      n: 2,
      label: "Build capture, consent and segments",
      days: 1.5,
      owner: "AIAE",
      summary: "Lead capture, duplicate check, consent and do-not-contact",
    },
    {
      n: 3,
      label: "Build messages, language and handoff",
      days: 2,
      owner: "AIAE",
      summary: "Contact window, follow-ups, language, sales handoff",
    },
    {
      n: 4,
      label: "Test in the development environment",
      days: 1,
      owner: "AIAE",
      summary: "All scenarios on synthetic data, test report",
    },
    {
      n: 5,
      label: "Package for MetLife handoff",
      days: 1,
      owner: "AIAE",
      summary: "Candidate, manifest, evidence and the development → main pull request",
    },
  ],

  tasks: [
    {
      id: "T-01",
      phase: 1,
      title: "Create the development environment",
      owner: "AIAE",
      estimate: "2 h",
      reqs: ["REQ-02", "REQ-04"],
      scenarios: [],
      deps: [],
      description: "Prepare a safe environment for building and testing.",
      detail:
        "Create a private environment and apply the approved controls before any build starts.",
    },
    {
      id: "T-02",
      phase: 1,
      title: "Load synthetic Indian leads",
      owner: "AIAE",
      estimate: "1 h",
      reqs: ["REQ-01"],
      scenarios: ["SC-01"],
      deps: ["T-01"],
      description: "Add realistic synthetic leads for the build and tests.",
      detail:
        "Load synthetic records shaped like the web and campaign lead forms. No customer data is used.",
    },
    {
      id: "T-03",
      phase: 2,
      title: "Lead capture from web and campaign forms",
      owner: "AIAE",
      estimate: "3 h",
      reqs: ["REQ-01"],
      scenarios: ["SC-01", "SC-02"],
      deps: ["T-02"],
      description: "Build the lead intake flow for web and campaign submissions.",
      detail:
        "Read lead_id, full_name, email, phone_e164 and channel_pref from each approved source.",
    },
    {
      id: "T-04",
      phase: 2,
      title: "Duplicate check by phone_e164 or email",
      owner: "AIAE",
      estimate: "3 h",
      reqs: ["REQ-01"],
      scenarios: ["SC-02", "SC-03"],
      deps: ["T-03"],
      description: "Prevent duplicate lead records across sources.",
      detail:
        "Match by phone_e164 first and email second so one person has one lead record.",
    },
    {
      id: "T-05",
      phase: 2,
      title: "Consent, opt-out and do-not-contact check",
      owner: "AIAE",
      estimate: "4 h",
      reqs: ["REQ-02"],
      scenarios: ["SC-04", "SC-05", "SC-06"],
      deps: ["T-04"],
      description: "Block contact when the lead has not given permission.",
      detail:
        "Check consent for the selected channel, opt-out status and the do-not-contact list before every message.",
    },
    {
      id: "T-06",
      phase: 2,
      title: "Journey segments",
      owner: "AIAE",
      estimate: "3 h",
      reqs: ["REQ-03"],
      scenarios: ["SC-07", "SC-08", "SC-09"],
      deps: ["T-04"],
      description: "Route each lead into the correct nurturing journey.",
      detail:
        "Place leads into young professional, life event, senior or dormant revival journeys.",
    },
    {
      id: "T-07",
      phase: 3,
      title: "Contact window and follow-up cap",
      owner: "AIAE",
      estimate: "4 h",
      reqs: ["REQ-04"],
      scenarios: ["SC-10", "SC-11", "SC-12"],
      deps: ["T-05", "T-06"],
      description: "Keep every message within the approved contact limits.",
      detail:
        "Allow messages only from 09:00 to 21:00 IST and stop after three follow-ups.",
    },
    {
      id: "T-08",
      phase: 3,
      title: "Preferred language templates",
      owner: "AIAE",
      estimate: "3 h",
      reqs: ["REQ-06"],
      scenarios: ["SC-16", "SC-17", "SC-18"],
      deps: ["T-07"],
      description: "Send each message in the lead’s preferred language.",
      detail:
        "Select an approved English or Hindi template. Use approved template messages for WhatsApp.",
    },
    {
      id: "T-09",
      phase: 3,
      title: "Priority rules and sales handoff",
      owner: "AIAE",
      estimate: "4 h",
      reqs: ["REQ-05"],
      scenarios: ["SC-13", "SC-14", "SC-15"],
      deps: ["T-07"],
      description: "Identify sales-ready leads and hand them to the sales team.",
      detail:
        "Calculate the rule-based priority score and send leads scoring 80 or more with a complete handoff record.",
    },
    {
      id: "T-10",
      phase: 3,
      title: "Sales screens: lead queue and lead profile",
      owner: "AIAE",
      estimate: "4 h",
      reqs: ["REQ-05"],
      scenarios: ["SC-15"],
      deps: ["T-09"],
      description: "Create the screens sales users need to review priority leads.",
      detail:
        "Build the approved lead queue and lead profile screens from Prototype V1.",
    },
    {
      id: "T-11",
      phase: 3,
      title: "Review the code changes",
      owner: "Design Reviewer",
      estimate: "1 h",
      reqs: ["REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06"],
      scenarios: [],
      deps: ["T-08", "T-09", "T-10"],
      description: "Check that the build matches every approved requirement.",
      detail:
        "Present a plain summary of the changes by flow step before code approval.",
    },
    {
      id: "T-12",
      phase: 4,
      title: "Decision log for every message and handoff",
      owner: "AIAE",
      estimate: "2 h",
      reqs: ["REQ-02", "REQ-05"],
      scenarios: ["SC-06", "SC-15"],
      deps: ["T-11"],
      description: "Make each automated decision traceable.",
      detail:
        "Record the rule, workflow and version behind every send, block and handoff decision.",
    },
    {
      id: "T-13",
      phase: 4,
      title: "Run all scenarios and write the test report",
      owner: "AIAE",
      estimate: "3 h",
      reqs: ["REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06"],
      scenarios: [],
      deps: ["T-12"],
      description: "Prove the build satisfies the approved requirements.",
      detail:
        "Run the approved scenarios against the exact build version and save the results in one report.",
    },
    {
      id: "T-14",
      phase: 5,
      title: "Package the candidate for handoff",
      owner: "AIAE",
      estimate: "1 day",
      reqs: ["REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06"],
      scenarios: [],
      deps: ["T-13"],
      description: "Bundle the candidate for MetLife-led validation.",
      detail:
        "Assemble the candidate version, build manifest, development evidence and limitations, and open the development → main pull request. AIAE does not merge it.",
    },
  ],

  /** Who does each task and what it waits on. `needs` are Enabler readiness ids. */
  taskExtras: {
    "T-01": { lead: "Environment agent", sub: "Provisioning subagent", retries: 1, needs: ["IT-03", "EN-S5"] },
    "T-02": { lead: "Data agent", sub: "Fixture subagent", retries: 1, needs: [] },
    "T-03": { lead: "Build lead agent", sub: "Intake subagent", retries: 2, needs: ["IT-01", "IT-02"] },
    "T-04": { lead: "Build lead agent", sub: "Matching subagent", retries: 2, needs: [] },
    "T-05": { lead: "Build lead agent", sub: "Consent subagent", retries: 2, needs: ["IT-06"] },
    "T-06": { lead: "Build lead agent", sub: "Journey subagent", retries: 2, needs: [] },
    "T-07": { lead: "Build lead agent", sub: "Scheduling subagent", retries: 2, needs: [] },
    "T-08": { lead: "Build lead agent", sub: "Language subagent", retries: 2, needs: [] },
    "T-09": { lead: "Build lead agent", sub: "Integration subagent", retries: 2, needs: ["IT-05", "EN-S2"] },
    "T-10": { lead: "Build lead agent", sub: "Interface subagent", retries: 2, needs: [] },
    "T-11": { lead: "Delivery agent", sub: "Pull request subagent", retries: 3, needs: ["IT-01", "IT-02"] },
    "T-12": { lead: "Build lead agent", sub: "Audit subagent", retries: 2, needs: [] },
    "T-13": { lead: "Test agent", sub: "Evidence subagent", retries: 2, needs: ["EN-S5"] },
    "T-14": { lead: "Delivery agent", sub: "Packaging subagent", retries: 1, needs: [] },
  },

  risks: [
    { id: "RK-1", title: "Access is granted late", detail: "Tasks that wait on Enabler readiness cannot start; the rest carry on.", mitigation: "Track each ticket's target date; re-plan the waiting tasks only." },
    { id: "RK-2", title: "Contact window not confirmed", detail: "The 09:00–21:00 IST window is an assumption until Compliance confirms.", mitigation: "Keep it as configuration; re-run the window cases when it changes." },
    { id: "RK-3", title: "Provider sandboxes unavailable", detail: "SMS and WhatsApp integrations use mock contracts if sandboxes are late.", mitigation: "Build to the mock contracts first; swap when access is verified." },
  ],

  /** Work MetLife leads after handoff. Not part of AIAE's estimate. */
  external: [
    "SIT, QA and UAT on the exact candidate, led by MetLife.",
    "Security, DevOps and cloud onboarding (checklist M2 and M3).",
    "Merging the development → main pull request.",
  ],

  /** Said under the plan, so nobody has to work out what to look at. */
  whatToCheck: [
    "Every approved requirement has at least one task and one scenario behind it.",
    "Every task that needs access names its Enabler readiness ticket, owner and required-before point.",
    "Consent, opt-out and do-not-contact are enforced before any message is prepared.",
    "The contact window is in IST and stays marked proposed until Compliance confirms.",
    "No task in this plan contacts a real customer.",
  ],
};

/**
 * The scenarios the plan is checked against, grouped by the requirement each one
 * proves. The cases for each scenario are the seven types in
 * `testCasesScreen.caseTypes`, so Plan, Requirements and Test read one set.
 */
const testScenarios = {
  version: 1,
  scenarios: [
    {
      id: "SC-01",
      req: "REQ-01",
      type: "happy",
      title: "A new web lead is captured once",
      given: "a lead submits the website form",
      when: "it is ingested",
      then: "one lead record exists with its source",
      data: "web form · +91 98xxx xxx01",
    },
    {
      id: "SC-02",
      req: "REQ-01",
      type: "edge",
      title: "Same phone number from two campaigns is merged",
      given: "two leads arrive with the same phone_e164",
      when: "the duplicate check runs",
      then: "they are stored as one lead with both sources",
      data: "phone_e164 match",
    },
    {
      id: "SC-03",
      req: "REQ-01",
      type: "edge",
      title: "Lead with email but no phone is kept",
      given: "a campaign lead has an email and no phone",
      when: "it is ingested",
      then: "it is kept and matched by email",
      data: "email only",
    },
    {
      id: "SC-04",
      req: "REQ-02",
      type: "happy",
      title: "Consented lead receives an email",
      given: "a lead has consent_active for email",
      when: "the first email is due",
      then: "it is queued and logged",
      data: "consent email = yes",
    },
    {
      id: "SC-05",
      req: "REQ-02",
      type: "compliance",
      title: "No SMS without SMS consent",
      given: "a lead has email consent but no SMS consent",
      when: "an SMS becomes due",
      then: "no SMS is sent and the block is logged",
      data: "consent sms = no",
    },
    {
      id: "SC-06",
      req: "REQ-02",
      type: "compliance",
      title: "Do-not-contact number gets no message",
      given: "a lead’s number is on the do-not-contact list",
      when: "any message becomes due",
      then: "nothing is sent and the block is logged",
      data: "DND listed",
    },
    {
      id: "SC-07",
      req: "REQ-03",
      type: "happy",
      title: "Young professional is placed in the right journey",
      given: "a lead aged 27 shows interest in term life",
      when: "segmenting runs",
      then: "the lead lands in the young professional journey",
      data: "age 27 · term life",
    },
    {
      id: "SC-08",
      req: "REQ-03",
      type: "happy",
      title: "Life event answer routes to the life event journey",
      given: "a lead reports a new child",
      when: "segmenting runs",
      then: "the lead lands in the life event journey",
      data: "survey_life_event = new child",
    },
    {
      id: "SC-09",
      req: "REQ-03",
      type: "edge",
      title: "Inactive lead moves to dormant revival",
      given: "a lead has had no activity for 180 days",
      when: "segmenting runs",
      then: "the lead lands in the dormant revival journey",
      data: "inactive 180 days",
    },
    {
      id: "SC-10",
      req: "REQ-04",
      type: "compliance",
      title: "Message due at 22:00 IST waits until 09:00 IST",
      given: "a follow-up is due at 22:00 IST",
      when: "the scheduler runs",
      then: "it is held and sent at 09:00 IST",
      data: "due 22:00 IST",
    },
    {
      id: "SC-11",
      req: "REQ-04",
      type: "compliance",
      title: "A 4th follow-up is never sent",
      given: "a lead has received 3 follow-ups",
      when: "a 4th would be due",
      then: "nothing is sent and the cap is logged",
      data: "follow-ups sent: 3",
    },
    {
      id: "SC-12",
      req: "REQ-04",
      type: "happy",
      title: "Message inside the window is sent on time",
      given: "a follow-up is due at 11:00 IST",
      when: "the scheduler runs",
      then: "it is sent at 11:00 IST",
      data: "due 11:00 IST",
    },
    {
      id: "SC-13",
      req: "REQ-05",
      type: "happy",
      title: "Lead at priority 80 goes to sales",
      given: "a lead’s score reaches 80",
      when: "the handoff runs",
      then: "the lead reaches the sales destination with a complete record",
      data: "score 80",
    },
    {
      id: "SC-14",
      req: "REQ-05",
      type: "negative",
      title: "Lead below 80 stays in nurture",
      given: "a lead’s score is 65",
      when: "the handoff check runs",
      then: "the lead stays in nurture",
      data: "score 65",
    },
    {
      id: "SC-15",
      req: "REQ-05",
      type: "happy",
      title: "Handoff record lists consent per channel",
      given: "a lead is handed to sales",
      when: "the record is created",
      then: "it includes consent for each channel",
      data: "handoff record",
    },
    {
      id: "SC-16",
      req: "REQ-06",
      type: "happy",
      title: "Hindi-preferring lead gets the Hindi template",
      given: "a lead prefers Hindi",
      when: "a message is due",
      then: "the approved Hindi template is used",
      data: "language = hi",
    },
    {
      id: "SC-17",
      req: "REQ-06",
      type: "happy",
      title: "English is the default when no preference is set",
      given: "a lead has no language preference",
      when: "a message is due",
      then: "the approved English template is used",
      data: "language empty",
    },
    {
      id: "SC-18",
      req: "REQ-06",
      type: "compliance",
      title: "WhatsApp uses template messages only",
      given: "a WhatsApp message is due",
      when: "it is prepared",
      then: "only an approved template message is sent",
      data: "channel = whatsapp",
    },
  ],
};

/**
 * The coding agent's run: the capability it implements, in the order it works
 * through them. One line per step becomes one row in the coding task table and
 * one line in the technical log, so the reviewer can see what was done and in
 * what order.
 */
const codingRun = {
  id: "#1",
  branch: "aiae/india-lead-nurturing-system",
  filesChanged: 8,
  requirementsImplemented: 6,
  tasks: [
    { id: "capture", label: "Lead capture", detail: "Web and campaign forms" },
    { id: "dedupe", label: "Duplicate check", detail: "phone_e164 or email" },
    {
      id: "consent",
      label: "Consent and do-not-contact",
      detail: "Per channel, before every message",
    },
    { id: "segment", label: "Journey segments", detail: "Four journeys" },
    {
      id: "window",
      label: "Contact window and follow-up cap",
      detail: "09:00–21:00 IST; 3 follow-ups max",
    },
    {
      id: "language",
      label: "Preferred language",
      detail: "English or Hindi templates",
    },
    {
      id: "handoff",
      label: "Sales handoff",
      detail: "Priority 80, complete record",
    },
    {
      id: "tests",
      label: "Tests",
      detail: "Consent, window and handoff checks",
    },
  ],
};

/**
 * What the coding agent changed, as it would arrive from the repository.
 *
 * Each file carries the code before and after the run, so the review screen can
 * diff it the way a repository would: a new file has nothing before it, an
 * edited file has both sides.
 */
const codeReview = {
  repo: "pnbmetlife-aiae/aiae-india-lead-nurturing-system",
  branch: "aiae/india-lead-nurturing-system",
  build: "#1",
  note: "A pull request is opened in Azure Repos after approval.",
  files: [
    {
      id: "lead_capture",
      name: "lead_capture.py",
      dir: "src/capture/",
      status: "A",
      before: "",
      after: `"""Capture web and campaign leads; match by phone_e164 or email (REQ-01)."""
from typing import Optional


def capture(form: dict) -> str:
    phone = to_e164(form.get("phone"), default_region="IN")
    lead = leads.find(phone_e164=phone) or leads.find(email=form.get("email"))
    if lead is None:
        lead = leads.create(full_name=form["full_name"], phone_e164=phone, email=form.get("email"))
        lead.add_source(form["source"])
    return lead.lead_id
`,
    },
    {
      id: "consent_check",
      name: "consent_check.py",
      dir: "src/consent/",
      status: "A",
      before: "",
      after: `"""Consent, opt-out and do-not-contact before every message (REQ-02)."""

from dnd import is_listed


def may_contact(lead, channel: str) -> bool:
    if is_listed(lead.phone_e164) or lead.opted_out:
        log_block(lead.lead_id, channel, "do-not-contact")
        return False
    return lead.consent_active(channel)
`,
    },
    {
      id: "journey_segment",
      name: "journey_segment.py",
      dir: "src/segment/",
      status: "A",
      before: "",
      after: `"""Place each lead in one journey (REQ-03)."""

JOURNEYS = ("young_professional", "life_event", "senior", "dormant_revival")


def segment(lead) -> str:
    if lead.days_since_activity >= 180:
        return "dormant_revival"
    if lead.age >= 60:
        return "senior"
    if lead.survey_life_event:
        return "life_event"
    return "young_professional"
`,
    },
    {
      id: "contact_window",
      name: "contact_window.py",
      dir: "src/nurture/",
      status: "A",
      before: "",
      after: `"""Contact window 09:00-21:00 IST and at most three follow-ups (REQ-04)."""

WINDOW = (time(9), time(21))
FOLLOW_UP_CAP = 3


def due(lead, at: datetime) -> bool:
    if not WINDOW[0] <= at.time() < WINDOW[1]:
        return False
    return lead.follow_ups_sent < FOLLOW_UP_CAP
`,
    },
    {
      id: "templates",
      name: "templates.py",
      dir: "src/nurture/",
      status: "M",
      before: `"""Approved message templates."""

TEMPLATES = {"en": ["welcome", "follow_up", "reminder"]}


def pick_template(lead, step):
    return TEMPLATES["en"][step]


def render(step, variables):
    return TEMPLATES["en"][step].format(**variables)


def steps_for(lead):
    return ["welcome", "follow_up", "reminder"]
`,
      after: `"""Approved message templates, per language and per channel (REQ-04, REQ-06)."""

LANGUAGES = ("en", "hi")
DEFAULT_LANGUAGE = "en"
WHATSAPP_TEMPLATE_PREFIX = "aiae_tpl_"

TEMPLATES = {
    "en": ["welcome", "follow_up", "reminder", "consent_needed", "advisor_intro"],
    "hi": ["welcome", "follow_up", "reminder", "consent_needed", "advisor_intro"],
}
APPROVED_WHATSAPP = {lang: list(steps) for lang, steps in TEMPLATES.items()}

CHANNEL_RULES = {
    "email": {"template_only": False, "max_length": 1200},
    "sms": {"template_only": False, "max_length": 480},
    "whatsapp": {"template_only": True, "max_length": 1024},
}


def pick_template(lead, step, channel):
    lang = lead.preferred_language if lead.preferred_language in LANGUAGES else DEFAULT_LANGUAGE
    if channel == "whatsapp":
        return APPROVED_WHATSAPP[lang][step]  # template messages only
    return TEMPLATES[lang][step]


def render(lead, step, channel, variables):
    body = pick_template(lead, step, channel)
    rendered = body.format(**variables)

    rules = CHANNEL_RULES.get(channel, CHANNEL_RULES["email"])
    if len(rendered) > rules["max_length"]:
        raise TemplateTooLong(channel, len(rendered), rules["max_length"])

    if rules["template_only"] and not rendered.startswith(WHATSAPP_TEMPLATE_PREFIX):
        raise UnapprovedWhatsAppTemplate(rendered[:40])

    return rendered


def steps_for(lead):
    steps = ["welcome", "follow_up", "reminder"]
    if lead.channel_pref == "whatsapp":
        return [WHATSAPP_TEMPLATE_PREFIX + step for step in steps]
    return steps


def preview(lead, channel):
    return [render(lead, step, channel, {}) for step in steps_for(lead)]
`,
    },
    {
      id: "sales_handoff",
      name: "sales_handoff.py",
      dir: "src/handoff/",
      status: "A",
      before: "",
      after: `"""Rule-based priority and the handoff record (REQ-05)."""

HANDOFF_SCORE = 80


def priority(lead) -> int:
    return lead.score  # rule-based, capped at 100


def handoff(lead) -> Optional[dict]:
    if priority(lead) < HANDOFF_SCORE:
        return None
    return {
        "lead_id": lead.lead_id,
        "consent": {c: lead.consent_active(c) for c in ("email", "sms", "whatsapp")},
        "score": priority(lead),
    }
`,
    },
    {
      id: "lead_queue",
      name: "LeadQueue.tsx",
      dir: "web/sales/",
      status: "M",
      before: `export function LeadQueue({ leads }) {
  return (
    <ul>
      {leads.map((lead) => (
        <li key={lead.id}>{lead.name}</li>
      ))}
    </ul>
  );
}
`,
      after: `export function LeadQueue({ leads }) {
  return (
    <ul>
      {leads.map((lead) => (
        <li key={lead.id}>
          <Link to={\`/advisor/lead-profile/\${lead.id}\`}>{lead.name}</Link>
          <SlaBadge remaining={lead.slaRemaining} />
        </li>
      ))}
    </ul>
  );
}
`,
    },
    {
      id: "test_consent_and_window",
      name: "test_consent_and_window.py",
      dir: "tests/",
      status: "A",
      before: "",
      after: `def test_sms_blocked_without_sms_consent(lead):
    assert may_contact(lead, "sms") is False


def test_follow_up_after_10pm_waits(lead):
    assert due(lead, at=datetime(2026, 10, 19, 22, 0)) is False


def test_fourth_follow_up_never_sent(lead_with_three):
    assert due(lead_with_three, at=NOW) is False
`,
    },
  ],
};

/**
 * Stage 06: the development environment is created, the schema is applied
 * and the synthetic data is loaded and validated.
 * It is created isolated from production, which is the whole point of it.
 * The steps below are what the environment agent does to set up the complete dev environment.
 */
const sandboxBuild = {
  banner: {
    title: "Synthetic data only",
    body: "This loads the synthetic dataset accepted in the Data stage. Only made-up records are used and production access is blocked.",
  },
  agent: {
    title: "Development environment steps",
    sub: "Environment agent · isolated from production",
  },
  steps: [
    {
      id: "create",
      label: "Create the development environment",
      detail: "Create the development environment (no production access)",
    },
    {
      id: "schema",
      label: "Apply database schema",
      detail: "Apply DDL/migrations to isolated schema",
    },
    {
      id: "seed",
      label: "Load the accepted synthetic dataset",
      detail: "Loads dataset v1 from the Data stage; nothing is designed here",
    },
    {
      id: "validate",
      label: "Validate records",
      detail: "Referential integrity, constraints, counts",
    },
    {
      id: "coverage",
      label: "Confirm test coverage",
      detail: "Smoke checks and required scenario coverage",
    },
    {
      id: "ready",
      label: "Ready",
      detail: "Development environment ready with synthetic data",
    },
  ],
  ready: {
    title: "Development environment ready with synthetic data",
    body: "Records passed validation and every approved test scenario has the data it needs. Only synthetic data is used and production access is blocked.",
  },
};
;

/**
 * Stage 03 output: the synthetic dataset and the mock contracts. Nothing here
 * is read from a real system; it is designed once, versioned and signed off,
 * and the build only loads it.
 */
const syntheticData = {
  version: "v1",
  banner: {
    title: "Synthetic data only",
    body: "Every record is made up. No real customer, lead or consent record is read, copied or masked. The source schemas in Sources are reference only.",
  },
  /** One row for each table in the data model, named as the model names it. */
  entities: [
    { id: "lead", label: "Lead", count: 400, note: "Web and campaign form submissions" },
    { id: "consent", label: "Consent", count: 640, note: "Per channel, with source and timestamp" },
    { id: "journey_assignment", label: "Journey assignment", count: 400, note: "One current journey per lead, with its history" },
    { id: "message_event", label: "Message event", count: 1200, note: "Email, SMS and WhatsApp template messages" },
    { id: "priority_score", label: "Priority score", count: 380, note: "Rule-based; leads with no activity have none" },
    { id: "sales_handoff", label: "Sales handoff", count: 60, note: "Leads at or above the priority score of 80" },
    { id: "campaign", label: "Campaign", count: 12, note: "Source codes the leads arrive from" },
  ],
  /** Rows the preview table shows; the full file is generated, never stored. */
  preview: [
    { id: "LD-1001", age: 27, language: "English", consent: "email · sms", dnd: false, score: 82, segment: "Young professional", created: "2026-09-12" },
    { id: "LD-1002", age: 41, language: "Hindi", consent: "email", dnd: false, score: 64, segment: "Life event", created: "2026-09-14" },
    { id: "LD-1003", age: 58, language: "Hindi", consent: "none", dnd: true, score: 41, segment: "Senior", created: "2026-09-15" },
    { id: "LD-1004", age: 34, language: "English", consent: "whatsapp · email", dnd: false, score: 91, segment: "Young professional", created: "2026-09-18" },
    { id: "LD-1005", age: 46, language: "Hindi", consent: "sms", dnd: false, score: 53, segment: "Dormant revival", created: "2026-09-21" },
    { id: "LD-1006", age: 29, language: "", consent: "email", dnd: false, score: 74, segment: "Life event", created: "2026-09-24" },
    { id: "LD-1007", age: 63, language: "Hindi", consent: "whatsapp", dnd: false, score: 12, segment: "Dormant revival", created: "2026-09-27" },
    { id: "LD-1008", age: 38, language: "English", consent: "email · sms · whatsapp", dnd: false, score: 80, segment: "Young professional", created: "2026-09-30" },
  ],
  /**
   * The stand-ins the POC runs against. Each says what it does and which
   * failures it can simulate, because the failure and recovery cases make a
   * dependency unavailable on purpose.
   */
  contracts: [
    { id: "mc-lead", title: "Lead store and duplicate check", kind: "Data store", detail: "Holds leads and matches on phone or email.", failures: ["Unavailable", "Match check unavailable"], reqs: ["REQ-01"] },
    { id: "mc-consent", title: "Consent service", kind: "Consent", detail: "Returns the consent decision per lead and channel, with source and time.", failures: ["Unavailable", "Returns an error"], reqs: ["REQ-02"] },
    { id: "mc-dnd", title: "Do-not-contact list", kind: "Data store", detail: "Says whether a number may be contacted at all.", failures: ["Unavailable"], reqs: ["REQ-02"] },
    { id: "mc-permission", title: "Permission check", kind: "Permission", detail: "Allows or denies an action for a role; denial carries no protected data.", failures: ["Denies every action"], reqs: ["REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06"] },
    { id: "mc-scheduler", title: "Scheduler and clock", kind: "Platform", detail: "Decides when a message is due, in IST, and can be set to any time.", failures: ["Stops and restarts", "Set to a boundary time"], reqs: ["REQ-04"] },
    { id: "mc-templates", title: "Template store", kind: "Data store", detail: "Holds the approved English and Hindi templates.", failures: ["Unavailable", "Template missing"], reqs: ["REQ-06"] },
    { id: "mc-campaign", title: "Email campaign provider", kind: "Integration stub", detail: "Accepts a template send and returns a delivery status.", failures: ["Unavailable", "Fails once, then recovers"], reqs: ["REQ-02", "REQ-04"] },
    { id: "mc-messaging", title: "SMS and WhatsApp provider", kind: "Integration stub", detail: "Accepts an approved template send and returns a delivery status. WhatsApp uses templates only.", failures: ["Unavailable", "Fails once, then recovers"], reqs: ["REQ-02", "REQ-06"] },
    { id: "mc-scoring", title: "Scoring service", kind: "Platform", detail: "Returns a lead's priority score from its opens, clicks and replies.", failures: ["Unavailable", "Returns a value out of range"], reqs: ["REQ-05"] },
    { id: "mc-sales", title: "Sales destination", kind: "Integration stub", detail: "Receives the lead and advisor summary and confirms receipt.", failures: ["Unavailable", "Fails once, then recovers"], reqs: ["REQ-05"] },
  ],
  gate: {
    code: "Data readiness",
    unlocks: "Plan",
    question: "Synthetic representation accepted?",
    signers: [
      { id: "data", role: "Data Owner", note: "Owns what the data represents", personId: "dir-002" },
      { id: "business", role: "Business Owner", note: "Confirms it stands for real behaviour", personId: "dir-001" },
    ],
  },
};

/**
 * The synthetic data the development environment is tested with.
 *
 * Everything here is generated: the records are made up, they are never read
 * from a production system, and they exist so the approved test scenarios have
 * something to run against.
 */
const sampleDataRun = {
  banner: {
    title: "Synthetic data only",
    body: "Only generated synthetic data is used and production access is blocked. No production systems or production records are accessed.",
  },
  agent: {
    title: "Data steps",
    sub: "Made-up records only \u00b7 production records are never read",
  },
  steps: [
    {
      id: "seed",
      label: "Load the accepted synthetic dataset",
      detail: "Loads dataset v1 from the Data stage; nothing is designed here",
    },
    {
      id: "validate",
      label: "Validate records",
      detail: "Referential integrity, constraints, counts",
    },
    {
      id: "coverage",
      label: "Confirm test coverage",
      detail: "Smoke checks and required scenario coverage",
    },
    {
      id: "ready",
      label: "Ready",
      detail: "Development environment ready with synthetic data",
    },
  ],
  ready: {
    title: "Synthetic data is loaded, validated and covered",
    body: "Records passed validation and every approved test scenario has the data it needs. Only synthetic data is used and production access is blocked.",
  },
};

/**
 * The test run: what the development environment does with the approved scenarios, and what it
 * finds. One scenario fails on the first run so the review, the proposed fix
 * and the re-test all have something real to show; the re-test passes.
 *
 * Every scenario carries the result the development environment observed and the count that
 * backs it, so the numbers on screen are never invented by the view.
 */
const testingRun = {
  versionLabel: "Version 1 · Build #1",
  leads: 400,
  datasetLabel: "synthetic India leads",
  failingScenario: "SC-04",

  /** The steps before any requirement is checked. */
  prepareSteps: [
    {
      id: "sandbox-env",
      label: "Provisioning the development environment",
      detail: "Approved existing capacity · India instance",
    },
    {
      id: "prepare",
      label: "Loading 400 synthetic India leads into the development environment",
      detail: "Synthetic data only · no customer data",
    },
    {
      id: "sandbox-health",
      label: "Health checks passed · simulated channels verified",
      detail: "Email, SMS and WhatsApp simulated",
    },
  ],

  /** The last step of every run: what is written down before the results show. */
  recordStep: {
    id: "record",
    label: "Saving results and evidence for Version 1 · Build #1",
    detail: "Traceability linked to approved plan",
  },

  /** What the repair run does, in order: the same controlled path as the build. */
  fixSteps: [
    {
      id: "apply",
      label: "Repairing src/consent/consent_check.py on feature/t-05-consent-fix",
    },
    {
      id: "pr",
      label: "Opening the pull request and running PR checks",
    },
    {
      id: "merge",
      label: "Merging the passing pull request into development",
    },
    {
      id: "restart",
      label: "Restarting the candidate (new development commit)",
    },
    {
      id: "targeted",
      label: "Re-running the 3 impacted cases on the affected leads",
    },
    {
      id: "safety",
      label: "Re-checking that leads without consent stay blocked",
    },
    {
      id: "all",
      label: "Re-running the regression set on 400 synthetic leads",
    },
    {
      id: "record",
      label: "Recording the re-test for Version 1 · Build #1",
    },
  ],

  /** What this validation does not cover. The limitation register in the report. */
  limitations: [
    { id: "L-1", text: "Run in a development environment on synthetic data only. This is not SIT, QA or UAT." },
    { id: "L-2", text: "SMS and WhatsApp providers are mock contracts; delivery is not tested against real providers." },
    { id: "L-3", text: "The contact window 09:00–21:00 IST is proposed until Compliance confirms it." },
    { id: "L-4", text: "No load, performance or penetration testing was run." },
    { id: "L-5", text: "Accessibility, security and integration testing are part of MetLife's SIT and QA and are not covered here." },
  ],

  /** The headline checks a business owner looks at first. */
  kpis: [
    {
      id: "consent",
      label: "Consent breaches",
      value: "0",
      hint: "Messages sent without consent",
    },
    {
      id: "quiet",
      label: "Contact-window breaches",
      value: "0",
      hint: "Sends outside 09:00–21:00 IST",
    },
    {
      id: "limit",
      label: "Follow-up limit breaches",
      value: "0",
      hint: "A 4th follow-up sent",
    },
    {
      id: "handoffs",
      label: "Handoffs routed",
      value: "36",
      hint: "At 80+ or a web-to-call request",
    },
  ],

  safety: [
    "Per-channel consent check locked on (REQ-02)",
    "Contact window 09:00–21:00 IST (proposed)",
    "At most 3 follow-ups (REQ-04)",
  ],

  environment: [
    { label: "Version", value: "Version 1 · Build #1" },
    { label: "Sandbox", value: "Development environment · India (synthetic data only)" },
    { label: "Data", value: "400 synthetic India leads · no customer data" },
    {
      label: "Messages",
      value: "Email, SMS and WhatsApp simulated · nothing sent",
    },
    { label: "Salesforce", value: "Read-only sandbox queue" },
  ],

  rules:
    "India data protection and contact rules: confirm with Compliance before anything goes live.",

  sampleLeads: [
    { id: "IN-0412", name: "Synthetic lead IN-0412" },
    { id: "IN-0588", name: "Synthetic lead IN-0588" },
    { id: "IN-0730", name: "Synthetic lead IN-0730" },
  ],

  /**
   * What the development environment saw for every scenario, and the count behind it. SC-04
   * also carries the pair it fails with on the first run.
   */
  results: {
    "SC-01": {
      observed: "31 repeat submissions merged into 31 leads",
      counter: "400 leads checked · 31 duplicates merged",
    },
    "SC-02": {
      observed: "12 repeat submissions merged into 12 leads, both sources kept",
      counter: "400 leads checked · 12 duplicates merged",
    },
    "SC-03": {
      observed: "46 email-only leads kept and matched by email",
      counter: "46 email-only · 0 dropped",
    },
    "SC-04": {
      observed: "296 of 296 consented leads got the first message",
      counter: "296 consented · 0 held back",
      failObserved:
        "3 consented leads got no first message (consent stored as ‘yes’)",
      failCounter: "296 consented · 3 held back",
    },
    "SC-05": {
      observed: "0 messages sent to 104 leads without consent for that channel",
      counter: "400 leads checked · 0 sent without consent",
    },
    "SC-06": {
      observed: "14 opt-outs; 0 messages after any of them",
      counter: "14 opt-outs · 0 messages after",
    },
    "SC-07": {
      observed: "97 of 97 in the young professional journey",
      counter: "97 leads · 0 mismatches",
    },
    "SC-08": {
      observed: "58 of 58 in the life event journey",
      counter: "58 leads · 0 mismatches",
    },
    "SC-09": {
      observed: "19 of 19 moved to revival",
      counter: "19 dormant · 0 missed",
    },
    "SC-10": {
      observed: "47 messages held; all sent from 09:00 IST",
      counter: "47 held · 0 outside the window",
    },
    "SC-11": {
      observed: "Highest count per lead: 3; no 4th follow-up",
      counter: "842 follow-ups · 0 over the limit",
    },
    "SC-12": {
      observed: "All 214 in-window messages sent on time",
      counter: "214 sent · 0 delayed",
    },
    "SC-13": {
      observed: "36 leads at 80+; slowest handoff 4 min 05 s",
      counter: "36 handoffs · 0 over 5 min",
    },
    "SC-14": {
      observed: "218 leads below 80 kept in nurture",
      counter: "218 leads · 0 handed off early",
    },
    "SC-15": {
      observed: "48 of 48 handoff summaries complete",
      counter: "48 summaries · 0 missing fields",
    },
    "SC-16": {
      observed: "83 of 83 got Hindi templates",
      counter: "83 Hindi leads · 0 in the wrong language",
    },
    "SC-17": {
      observed: "32 of 32 without a preference got English",
      counter: "32 without preference · 0 errors",
    },
    "SC-18": {
      observed: "388 WhatsApp messages, all from approved templates",
      counter: "388 messages · 0 free text",
    },
  },

  /** The one failure of the first run, with everything needed to decide on it. */
  issue: {
    id: "ISSUE-01",
    title: "3 consented leads were held back",
    severity: "Medium",
    req: "REQ-02",
    scenario: "SC-04",
    leads: 3,
    source: "Older web form records",
    happened:
      "Three synthetic leads with active consent never received their first message. The consent check treated them as not consented. No message was sent to anyone without consent.",
    why: "Older web form records store consent_active as the text ‘yes’ instead of true, so the check did not recognise it.",
    fix: "Read consent values the same way everywhere: true, 1, ‘yes’ and ‘Y’ mean consented. Opt-out and do-not-contact still block every message. The change is one function in src/consent/consent_check.py.",
    file: "src/consent/consent_check.py",
    diff: [
      ["+", 'CONSENTED = {True, 1, "1", "yes", "Y", "y"}'],
      ["+", ""],
      [" ", "def has_consent(lead, channel):"],
      ["-", "    return lead.consent_active is True"],
      ["+", "    if lead.opted_out or lead.do_not_contact:"],
      ["+", "        return False"],
      ["+", "    return lead.consent_active in CONSENTED"],
    ],
    safety: [
      "Opt-out and do-not-contact still block every message (SC-05 and SC-06 run again).",
      "Only the consent check changes.",
      "The fix goes into Version 1 and the test report shows the issue and its re-test.",
    ],
    retest: [
      "3 targeted cases: the leads stored with ‘yes’",
      "Then every scenario on the same synthetic leads",
    ],
  },

  approver: "Priya Sharma",
};

/**
 * User testing (UAT): the isolated test app, the scenarios testers follow on
 * the live URL, and the seed state the run starts in (four scenarios passed,
 * one untouched, one failed with tester feedback).
 */
const userTesting = {
  version: 1,
  protoVersion: 1,
  liveUrl: "https://uat-leadnurture.metlife.in/systems/sys-001",
  expiryDays: 14,
  datasetLabel: "400 synthetic India leads · no customer data",
  dateLabel: "Dates are shown as DD/MM/YYYY",
  testers: [
    {
      key: "business",
      initials: "PS",
      name: "Priya Sharma",
      role: "Business tester · Business Owner",
    },
    {
      key: "technical",
      initials: "RG",
      name: "Rohan Gupta",
      role: "Technical tester · UAT Approver",
    },
  ],
  deploySteps: [
    { id: "create", label: "Creating the test app (prototype v1)" },
    { id: "load", label: "Loading 400 synthetic India leads · no customer data" },
    { id: "smoke", label: "Running smoke checks on every screen" },
    { id: "ready", label: "Test app ready for testers" },
  ],
  seed: {
    "UAT-01": "passed",
    "UAT-02": "passed",
    "UAT-03": "passed",
    "UAT-04": "passed",
    "UAT-05": "not-started",
    "UAT-06": "failed",
  },
  feedback: {
    "UAT-01": "Captured once with the campaign source intact.",
    "UAT-02": "The 02:00 IST send was held and the SMS block was logged.",
    "UAT-03": "Hindi copy rendered correctly on the message timeline.",
    "UAT-04": "Routing dropped the lead straight into the call queue.",
    "UAT-06":
      "The summary shows 05/12/2025 instead of the DD/MM/YYYY format the sales team expects.",
  },
  scenarios: [
    {
      id: "UAT-01",
      req: "REQ-01",
      role: "business",
      title: "Young professional journey captures one lead",
      screen: "lead-form",
      steps: [
        "Open the lead form from the campaign link",
        "Submit with phone +91 98xxx xxx01 and an email address",
        "Confirm the thank-you screen, then check the sales queue",
      ],
      expected:
        "One lead exists with its campaign source and a follow-up task for tomorrow.",
      observed:
        "One lead created, source = Meta campaign, follow-up task scheduled.",
    },
    {
      id: "UAT-02",
      req: "REQ-04",
      role: "business",
      title: "Contact window stops a 02:00 IST send",
      screen: "lead-queue",
      steps: [
        "Open a lead whose first message is due at 02:00 IST",
        "Run the send for email and SMS",
        "Check the queue and the block log",
      ],
      expected:
        "The email waits for 09:00 IST; the SMS is blocked and logged as outside the contact window.",
      observed:
        "Email held for 09:00 IST; SMS blocked with the reason recorded.",
    },
    {
      id: "UAT-03",
      req: "REQ-06",
      role: "business",
      title: "Hindi messages for Hindi-preferring leads",
      screen: "nurture-timeline",
      steps: [
        "Open a lead whose preferred language is Hindi",
        "Send the scheduled first message",
        "Check the message timeline and the rendered copy",
      ],
      expected:
        "The message is composed in Hindi and the timeline shows the Hindi copy.",
      observed: "Hindi copy rendered correctly on the timeline.",
    },
    {
      id: "UAT-04",
      req: "REQ-05",
      role: "technical",
      title: "Web-to-call goes straight to sales",
      screen: "handoff",
      steps: [
        "Score a lead to 80 or above",
        "Let the handoff fire",
        "Open the sales queue and the handoff record",
      ],
      expected:
        "The lead appears in the sales queue with the summary and a call task.",
      observed:
        "Handoff delivered with the summary; call task created for sales.",
    },
    {
      id: "UAT-05",
      req: "REQ-02",
      role: "technical",
      title: "An opted-out lead gets no messages",
      screen: "preferences",
      steps: [
        "Open a lead that opted out of email and SMS",
        "Run every scheduled message for that lead",
        "Check the timeline and the block log",
      ],
      expected:
        "No message is sent, the block is logged, and the consent screen shows the opt-out.",
      observed: "Not recorded yet.",
    },
    {
      id: "UAT-06",
      req: "REQ-05",
      role: "technical",
      title: "Sales handoff summary is complete",
      screen: "lead-profile",
      steps: [
        "Open the lead profile after the handoff",
        "Check the summary fields and the activity list",
        "Confirm the next-step date format",
      ],
      expected:
        "The summary shows score, consent, last touch and the next step with dates as DD/MM/YYYY.",
      observed:
        "Summary complete: score, consent and last touch all present.",
      failObserved:
        "Summary fields are complete, but the next-step date shows 05/12/2025 in MM/DD order.",
    },
  ],
  screenGroups: [
    {
      id: "customer",
      label: "Customer",
      screens: [
        { id: "lead-form", label: "Lead form" },
        { id: "preferences", label: "Contact preferences & consent" },
        { id: "thanks", label: "Thank you" },
      ],
    },
    {
      id: "sales",
      label: "Sales",
      screens: [
        { id: "lead-queue", label: "Sales queue" },
        { id: "lead-profile", label: "Lead profile" },
        { id: "nurture-timeline", label: "Message timeline" },
        { id: "handoff", label: "Handoff" },
      ],
    },
    {
      id: "manager",
      label: "Manager",
      screens: [
        { id: "campaign-dashboard", label: "Campaign dashboard" },
      ],
    },
  ],
};

/**
 * Stage 09 · Candidate handoff. AIAE's initial generation ends here: it hands a
 * versioned candidate and an open, unmerged development → main pull request to
 * MetLife. It never merges, never writes to main, never runs MetLife's SIT, QA
 * or UAT, and never claims final acceptance.
 */
const candidateHandoff = {
  readiness: [
    { id: "demo", label: "Demonstration cleared the candidate to package" },
    { id: "commit", label: "Exact development commit verified" },
    { id: "trace", label: "Traceability register complete" },
    { id: "package", label: "Candidate package assembled" },
  ],
  package: [
    { id: "candidate", title: "Versioned candidate", detail: "Version and development commit" },
    { id: "manifest", title: "Build manifest and hashes", detail: "Files, hashes and dependency versions" },
    { id: "evidence", title: "Development test report", detail: "Evidence tied to this commit" },
    { id: "spec", title: "Draft SIT, QA and UAT specification", detail: "Draft and unexecuted. MetLife executes and approves." },
    { id: "limits", title: "Limitation register", detail: "What the development validation does not cover" },
    { id: "history", title: "Correction history", detail: "Corrections made since the first candidate" },
  ],
  decisions: [
    { id: "ready", label: "Ready for MetLife validation", hint: "Hands the candidate and the open pull request to MetLife." },
    { id: "return", label: "Return for correction", hint: "Sends the candidate back to Build or Test with the reason." },
    { id: "close", label: "Close", hint: "Ends this candidate. Nothing is handed over." },
  ],
  owners: [
    { id: "business", role: "Business Owner", personId: "dir-001" },
    { id: "technical", role: "AIAE Technical Reviewer", personId: "dir-004" },
  ],
  boundary: [
    "AIAE does not merge the pull request or write to main.",
    "AIAE does not run SIT, QA or UAT, or claim final acceptance.",
    "MetLife leads SIT, QA and UAT on this exact candidate.",
  ],
};


/**
 * Monitoring connections: how the live system is wired to the sources AIAE
 * reads for analysis. Sampled evidence only until a monitoring service is
 * connected — nothing is written back to any source.
 */
const monitoringConnections = {
  environment: {
    environment: "production",
    region: "India",
    resourceGroup: "lead-nurturing-prod",
    identity: "aiae-monitoring-reader",
    url: "https://lead-nurturing.metlife.in",
    database: "lead-nurturing-prod / monitoring views",
    logs: "lead-nurturing-prod-logs / AppTraces",
    metrics: "lead-nurturing-prod-insights",
    campaign: "campaign-events-readonly",
    sales: "sales-handoff-readonly",
    langsmith: "lead-nurturing-prod-traces",
    alerts: "lead-nurturing-operations",
  },

  setupFields: [
    {
      id: "database",
      label: "Application database",
      hint: "Ask the Data Owner for the database resource name and the approved reporting views.",
      example: "lead-nurturing-prod / monitoring views",
      required: true,
    },
    {
      id: "logs",
      label: "Application logs",
      hint: "Ask Operations for the log workspace and the application log table.",
      example: "lead-nurturing-prod-logs / AppTraces",
      required: true,
    },
    {
      id: "metrics",
      label: "Metrics and traces",
      hint: "Select the Application Insights resource that receives metrics and traces from this system.",
      example: "lead-nurturing-prod-insights",
      required: true,
    },
    {
      id: "campaign",
      label: "Campaign delivery events",
      hint: "Use the connection reference for delivery, failure and unsubscribe events.",
      example: "campaign-events-readonly",
      required: true,
    },
    {
      id: "sales",
      label: "Sales handoff outcomes",
      hint: "Use the read-only connection reference for handoff and first-contact results.",
      example: "sales-handoff-readonly",
      required: true,
    },
    {
      id: "langsmith",
      label: "LangSmith AI traces",
      hint: "Add the trace collection if this system uses AI. Keep sensitive prompt values redacted.",
      example: "lead-nurturing-prod-traces",
    },
    {
      id: "alerts",
      label: "Alert destination",
      hint: "Use an approved Teams or email destination reference.",
      example: "lead-nurturing-operations",
    },
  ],

  readinessChecks: [
    {
      title: "Environment access",
      body: "Confirm the monitoring service can reach the application and selected resources.",
    },
    {
      title: "Read-only access",
      body: "Confirm the identity can read the approved views and logs without changing data.",
    },
    {
      title: "Recent evidence",
      body: "Read a recent database record, log event, metric and delivery or handoff result.",
    },
    {
      title: "Analysis and alerts",
      body: "Confirm the first analysis appears in System health and a test alert reaches the selected destination.",
    },
  ],

  /** Sample evidence sources. `status` is the as-shipped sample state. */
  sources: [
    {
      id: "database",
      name: "Application database",
      icon: "database",
      provider: "Approved application data store",
      data: "Lead status, consent, journey events, follow-up times and handoff state.",
      analysis:
        "Lead progress, consent checks, follow-up timing and handoff completion.",
      impact:
        "Lead progress, consent, follow-up and handoff analysis are unavailable.",
      owner: "Data Owner",
      status: "connected",
      mode: "demo",
    },
    {
      id: "logs",
      name: "Application logs",
      icon: "file-text",
      provider: "Azure Monitor / Log Analytics",
      data: "Errors, failed calls, retries, duplicate events, delays and workflow failures.",
      analysis: "Failure grouping, recurring errors and reproducible technical findings.",
      impact:
        "Errors, failures, retries and duplicate-event analysis are unavailable.",
      owner: "Repository Owner",
      status: "connected",
      mode: "demo",
    },
    {
      id: "metrics",
      name: "Metrics and traces",
      icon: "activity",
      provider: "Application Insights / Azure Monitor",
      data: "Response time, throughput, dependency timing, resource use and approved traces.",
      analysis: "Latency, throughput, capacity and dependency bottleneck analysis.",
      impact: "Response-time, throughput, resource and trace analysis are unavailable.",
      owner: "Repository Owner",
      status: "connected",
      mode: "demo",
    },
    {
      id: "campaign",
      name: "Campaign delivery events",
      icon: "send",
      provider: "Adobe Campaign and approved SMS / WhatsApp providers",
      data: "Sends, delivery, bounce, failure, unsubscribe and provider timestamps.",
      analysis: "Delivery performance, channel failures and contact-rule evidence.",
      impact:
        "Delivery, bounce, unsubscribe and channel-failure analysis are unavailable.",
      owner: "Campaign Owner",
      status: "needs-approval",
      mode: null,
    },
    {
      id: "sales",
      name: "Sales handoff outcomes",
      icon: "hand-off",
      provider: "Salesforce",
      data: "Handoff created, assignment, first contact time and permitted outcome fields.",
      analysis: "Handoff completion, time to first contact and agreed outcome measures.",
      impact: "Sales handoff completion and outcome analysis are unavailable.",
      owner: "Business Owner",
      status: "connected",
      mode: "demo",
    },
    {
      id: "agent",
      name: "AIAE run results",
      icon: "bot",
      provider: "AIAE audit evidence",
      data: "Agent decisions, tool results, failures, approvals and recurring behaviour patterns.",
      analysis: "Agent reliability, tool failures and recurring behaviour analysis.",
      impact: "Agent decision and tool-failure analysis are unavailable.",
      owner: "AIAE Platform Owner",
      status: "available",
      builtIn: true,
      mode: "built-in",
    },
  ],
};

/**
 * Monitoring overview (S38): the standing health picture for the live system —
 * hero funnel, headline measures per time range and the AIAE suggestions that
 * are waiting for a decision. Sample evidence only.
 */
const monitoringOverview = {
  trafficNote: "POC: only leads with valid consent for a channel are contacted.",
  healthTitle: "Running normally",
  healthBody:
    "No breach appears in the latest configured sample evidence; one message-language suggestion needs review.",
  heroLabel: "leads handed to sales",

  ranges: {
    "24h": { factor: 1 / 30, label: "last 24 hours", prevLabel: "previous day" },
    "7d": { factor: 7 / 30, label: "last 7 days", prevLabel: "previous 7 days" },
    "30d": { factor: 1, label: "last 30 days", prevLabel: "previous 30 days" },
  },

  funnel: [
    { id: "selected", label: "Selected", count: 3400 },
    { id: "passed", label: "Consent passed", count: 2210 },
    { id: "messaged", label: "Messaged", count: 2050 },
    { id: "replied", label: "Replied", count: 236 },
    { id: "handedOff", label: "Handed to sales", count: 74 },
  ],

  funnelPrev: [3310, 2120, 1960, 198, 61],

  filters: {
    journeys: [
      { value: "senior", label: "Senior customer", share: 0.38, mult: [1, 1.05, 1, 1.2, 1.25] },
      { value: "dormant", label: "Dormant revival", share: 0.62, mult: [1, 0.97, 1, 0.88, 0.85] },
    ],
    sources: [
      { value: "web", label: "Website / campaign forms", share: 0.45, mult: [1, 1.04, 1, 1.05, 1.05] },
      { value: "history", label: "Earlier campaign leads", share: 0.55, mult: [1, 0.97, 1, 0.96, 0.96] },
    ],
    channels: [
      { value: "email", label: "Email · Adobe Campaign", share: 0.68, mult: [1, 1, 1, 1, 1] },
      { value: "sms", label: "SMS", share: 0.22, mult: [1, 1, 1, 0.82, 0.82] },
      { value: "whatsapp", label: "WhatsApp (template messages)", share: 0.1, mult: [1, 1, 1, 0.65, 0.65] },
    ],
  },

  breakdowns: {
    journeyTitle: "Handed to sales, by journey",
    journeyStage: 4,
    sourceTitle: "Selected, by source",
    sourceStage: 0,
  },

  stuck: [
    {
      id: "hindi",
      icon: "language",
      count: 640,
      label: "{n} seniors who prefer Hindi get English revival messages",
      reason: "Version 1 sends revival messages in English only.",
      recId: "REC-IN-01",
    },
    {
      id: "dnc",
      icon: "shield",
      count: 312,
      label: "{n} leads on the do-not-contact list",
      reason: "They get no messages, as designed.",
    },
    {
      id: "template",
      icon: "message",
      count: 38,
      label: "{n} WhatsApp messages waiting for an approved template",
      reason:
        "WhatsApp sends approved template messages only; email went out instead.",
    },
  ],

  dropText:
    "Biggest drop: 88% of messaged leads have not replied yet. REC-IN-01 looks at seniors who prefer Hindi.",

  incidents: 0,
  incidentLog: [
    {
      id: "INC-OK",
      status: "Closed",
      title: "No open incidents",
      detail: "Guardrails and delivery checks are normal in this range.",
      timeAgo: "45 min ago",
    },
  ],

  kpis: [
    {
      id: "recheck",
      label: "Consent recheck pass rate",
      unit: "%",
      values: { "24h": "66", "7d": "65", "30d": "65" },
      deltas: {
        "24h": "+1 pt vs previous day",
        "7d": "No change",
        "30d": "+1 pt vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "success" },
      spark: [64, 64.5, 63.8, 65, 64.2, 65.1, 64.8, 65.5, 65, 64.6, 65.2, 65, 64.9, 65],
    },
    {
      id: "reply",
      label: "Reply rate",
      unit: "%",
      values: { "24h": "10.9", "7d": "11.4", "30d": "11.5" },
      deltas: {
        "24h": "−0.6 pts",
        "7d": "+0.4 pts",
        "30d": "+1.4 pts vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "success", "30d": "success" },
      spark: [10.1, 10.3, 10.2, 10.6, 10.9, 10.7, 11.1, 11, 11.3, 11.2, 11.5, 11.4, 11.3, 11.5],
    },
    {
      id: "optout",
      label: "Opt-out rate",
      unit: "%",
      values: { "24h": "1.5", "7d": "1.4", "30d": "1.4" },
      deltas: {
        "24h": "+0.1 pts",
        "7d": "No change",
        "30d": "−0.2 pts vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "success" },
      spark: [1.6, 1.55, 1.6, 1.5, 1.55, 1.45, 1.5, 1.42, 1.48, 1.4, 1.45, 1.4, 1.42, 1.4],
    },
    {
      id: "failures",
      label: "Delivery failures",
      unit: "%",
      values: { "24h": "0.6", "7d": "0.6", "30d": "0.6" },
      deltas: {
        "24h": "No change",
        "7d": "No change",
        "30d": "No change",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "neutral" },
      spark: [0.6, 0.62, 0.58, 0.6, 0.61, 0.59, 0.6, 0.58, 0.62, 0.6, 0.59, 0.6, 0.61, 0.6],
    },
    {
      id: "p95",
      label: "p95 send delay",
      unit: "min",
      values: { "24h": "5.2", "7d": "5.0", "30d": "5.0" },
      hint: "Limit 10 min · 8.2 min at 09:00 IST",
      spark: [5.1, 5.0, 5.05, 4.95, 5.0, 4.9, 5.0, 5.05, 4.95, 5.0, 4.98, 5.0, 5.02, 5.0],
    },
  ],

  guardrailStats: [
    {
      id: "consent",
      label: "Consent rechecked",
      value: "100%",
      detail:
        "Every one of {sends} revival messages rechecked consent for its channel first.",
      scale: { sends: 5240 },
    },
    {
      id: "dnc",
      label: "Do-not-contact respected",
      value: "0",
      valueNote: "breaches",
      detail: "{dnc} leads on the do-not-contact list got nothing.",
      scale: { dnc: 312 },
    },
    {
      id: "window",
      label: "Contact-window holds",
      value: "{holds}",
      valueNote: "held",
      detail:
        "Messages due outside 09:00–21:00 IST were held until 09:00 IST.",
      scale: { holds: 455 },
    },
  ],

  suggestions: [
    {
      id: "REC-IN-01",
      kind: "business",
      title: "Send revival messages in Hindi to Hindi-preferring seniors",
      summary:
        "Seniors who chose Hindi reply far less often to English revival messages. Sending the approved Hindi templates to them should bring replies close to the English-speaking group.",
      evidence:
        "In 30 days, 640 seniors who chose Hindi replied to 4.1% of English revival messages, versus 9.8% for seniors who chose English.",
      sample: "640 leads in 30 days",
      validation: "Development sample · outcome not yet validated by MetLife",
      reqs: ["REQ-06"],
      reqTitle:
        "Messages in the lead’s preferred language (English or Hindi)",
      effect: "+40 replies a month (estimate)",
      impact: "+40 replies a month",
      approverRoles: ["businessOwner", "compliance"],
      compliance: true,
      complianceNote:
        "Compliance is added automatically because the outreach wording changes.",
      technical: [
        "Language + segment: choose the Hindi revival template when the preferred language is Hindi; otherwise English.",
        "Templates: use only Hindi templates approved by Compliance; WhatsApp stays template messages only.",
        "Consent per channel and the do-not-contact recheck do not change.",
      ],
     },
   ],
};

/**
 * Change definitions: what a governed change from a suggestion actually
 * contains. One change at a time per system; Version 1 keeps running while the
 * next version is scoped, built and tested. Placeholders filled by changeKit:
 * {v} {base} {existing} {total} {newFrom} {newTo} {leads} {env} and the role
 * names {businessOwner} {compliance} {deploymentOwner} {uatTech} {uatBiz}.
 */
const changeDefs = [
  {
    recId: "REC-IN-01",
    kind: "business",
    title: "Send revival messages in Hindi to Hindi-preferring seniors",
    summary:
      "Here is the change in plain words. Today every revival message goes out in English. In Version {v}, seniors whose preferred language is Hindi get the approved Hindi templates instead.\n\nWhy: in 30 days, 640 seniors who chose Hindi replied to 4.1% of English revival messages, versus 9.8% for seniors who chose English.\n\nVersion {base} keeps running while I build and test this. Because the outreach wording changes, Compliance approves too. I have 3 quick questions.",
    questions: [
      {
        id: "q1",
        text: "Use the Hindi templates in every channel, or email only first?",
        why: "Hindi email templates are approved; the SMS and WhatsApp templates need Compliance to confirm the wording.",
        options: [
          {
            value: "all",
            label: "Email, SMS and WhatsApp",
            recommended: true,
            note: "All three channels, with templates approved by Compliance.",
          },
          {
            value: "email",
            label: "Email only first",
            note: "Noted. SMS and WhatsApp stay in English for now.",
          },
        ],
      },
      {
        id: "q2",
        text: "What if a Hindi template is not approved yet for a message?",
        why: "Holding a message delays the revival; English keeps it going.",
        options: [
          {
            value: "english",
            label: "Fall back to English",
            recommended: true,
            note: "The English template goes out instead, and monitoring counts these cases.",
          },
          {
            value: "hold",
            label: "Hold the message",
            note: "Noted. The message waits until the Hindi template is approved.",
          },
        ],
      },
      {
        id: "q3",
        text: "Trial for 30 days, then compare with Version {base}?",
        why: "A trial shows whether replies really rise.",
        options: [
          {
            value: "trial",
            label: "Yes, 30-day trial",
            recommended: true,
            note: "I will compare both versions after 30 days.",
          },
          {
            value: "keep-on",
            label: "No trial, keep it on",
            note: "Understood.",
          },
        ],
      },
    ],
    closing:
      "Thanks. The scope is ready: REQ-06 changes and 3 new scenarios ({newFrom} to {newTo}) are added. {businessOwner} and {compliance} approve the scope.",
    diff: {
      reqId: "REQ-06",
      reqTitle:
        "Messages in the lead\u2019s preferred language (English or Hindi)",
      before:
        "Messages in the lead\u2019s preferred language (English or Hindi). Revival messages are sent in English only.",
      after:
        "Messages, including revival messages, in the lead\u2019s preferred language (English or Hindi), using templates approved by Compliance. If a Hindi template is not approved yet, the English one is sent.",
      afterBy: {
        q2: {
          hold: "Messages, including revival messages, in the lead\u2019s preferred language (English or Hindi), using templates approved by Compliance. If a Hindi template is not approved yet, the message is held.",
        },
      },
    },
    flow: ["segment"],
    flowNote:
      "Only the language step changes. Consent and do-not-contact are rechecked as before.",
    scenarios: [
      {
        text: "Hindi-preferring senior gets the Hindi revival message",
        type: "happy",
      },
      {
        text: "Lead without a language preference gets English",
        type: "edge",
      },
      {
        text: "Lead who opted out of WhatsApp gets no WhatsApp message in any language",
        type: "compliance",
      },
    ],
    unchanged: [
      "Consent per channel and do-not-contact recheck (REQ-02)",
      "Contact window and follow-up limit (REQ-04)",
      "Handoff to sales (REQ-05)",
    ],
    approverRoles: ["businessOwner", "compliance"],
    complianceNote:
      "Compliance is added automatically because the outreach wording changes.",
    build: {
      steps: [
        { id: "scope", label: "Reading the approved scope: REQ-06 updated", ms: 900 },
        {
          id: "templates",
          label: "Linking the approved Hindi revival templates",
          ms: 1300,
        },
        {
          id: "language",
          label: "Choosing the template by preferred language",
          ms: 1200,
        },
        { id: "scenarios", label: "Writing scenarios {newFrom} to {newTo}", ms: 1000 },
        {
          id: "sandbox",
          label: "Building Version {v} in the development environment",
          ms: 1300,
        },
      ],
    },
    test: {
      steps: [
        {
          id: "existing",
          label: "Running the {existing} existing scenarios on {leads} synthetic leads",
          ms: 1500,
        },
        { id: "new", label: "Running the new scenarios {newFrom} to {newTo}", ms: 1100 },
        {
          id: "compare",
          label: "Comparing Version {v} with Version {base} on the same leads",
          ms: 1300,
        },
        { id: "evidence", label: "Saving evidence for Version {v}", ms: 800 },
      ],
    },
    comparison: [
      { label: "Scenarios passed", v1: "{existing} of {existing}", v2: "{total} of {total}", tone: "same" },
      {
        label: "Replies from Hindi-preferring seniors (sample)",
        v1: "4.1%",
        v2: "9.0% (estimate)",
        tone: "better",
      },
      { label: "Consent breaches", v1: "0", v2: "0", tone: "same" },
      { label: "Do-not-contact breaches", v1: "0", v2: "0", tone: "same" },
      { label: "Contact-window breaches", v1: "0", v2: "0", tone: "same" },
    ],
    effect: "+40 replies a month (estimate)",
    effectNote:
      "Based on 30 days of pilot traffic. Monitoring compares both versions during the trial.",
    userCheck: [
      {
        id: "UC-1",
        text: "Hindi-preferring senior receives the Hindi revival email",
        tester: "uatBiz",
        expected: "The approved Hindi template, inside the contact window.",
      },
      {
        id: "UC-2",
        text: "Lead on the do-not-contact list still gets nothing",
        tester: "uatTech",
        expected: "No message in any channel or language.",
      },
    ],
    release: {
      notes: [
        "Seniors who prefer Hindi get revival messages in Hindi, using templates approved by Compliance.",
        "Everyone else still gets English.",
        "Consent, do-not-contact, the contact window and the follow-up limit do not change.",
        "{total} of {total} scenarios passed on {leads} synthetic leads.",
      ],
      rollout: "India pilot",
      approverRole: "deploymentOwner",
      steps: [
        { id: "send", label: "Sent to {deploymentOwner} for release approval", ms: 1000 },
        { id: "approve", label: "{deploymentOwner} approved the release", ms: 1500 },
        { id: "switch", label: "Switching the India pilot to Version {v}", ms: 1300 },
        {
          id: "check",
          label: "Checking the first messages against the guardrails",
          ms: 1200,
        },
        { id: "monitor", label: "Monitoring Version {v}", ms: 800 },
      ],
      rollback:
        "Roll back to Version {base} at any time, in one step. Records are kept.",
    },
  },
];

/** Builds a definition for a change started from free text rather than a suggestion. */
const manualChangeDef = (summary) => {
  const title = String(summary || "Update this system").trim();
  const lower = title.charAt(0).toLowerCase() + title.slice(1);

  return {
    recId: "MANUAL",
    kind: "manual",
    title,
    summary: `Here is the change in plain words. You asked AIAE to update this existing system: ${lower}. Version {base} keeps running while I scope, build and test Version {v}.`,
    questions: [
      {
        id: "q1",
        text: "Should this update apply to the running version after testing?",
        why: "The current version keeps running until release approval.",
        options: [
          {
            value: "yes",
            label: "Yes, prepare Version {v}",
            recommended: true,
            note: "I will prepare the next version and keep Version {base} live.",
          },
          {
            value: "draft",
            label: "Scope it as a draft first",
            note: "I will keep it in scope until you approve build.",
          },
        ],
      },
      {
        id: "q2",
        text: "Keep existing consent, contact-window and follow-up guardrails unchanged?",
        why: "Changing safety rules usually needs a separate compliance review.",
        options: [
          {
            value: "keep",
            label: "Yes, keep guardrails",
            recommended: true,
            note: "Existing guardrails stay unchanged.",
          },
          {
            value: "review",
            label: "Review guardrails too",
            note: "I will add a compliance check to the scope.",
          },
        ],
      },
      {
        id: "q3",
        text: "Compare Version {v} with Version {base} in monitoring after release?",
        why: "Monitoring should show whether the update helped.",
        options: [
          {
            value: "compare",
            label: "Yes, compare versions",
            recommended: true,
            note: "Monitoring will compare both versions after release.",
          },
          {
            value: "standard",
            label: "Standard monitoring only",
            note: "The normal monitoring views stay on.",
          },
        ],
      },
    ],
    closing:
      "Thanks. The scope is ready. Check \"What changes\" and approve the scope when you are happy.",
    diff: {
      reqId: "REQ-06",
      reqTitle: "Hand off ready leads to advisors",
      before: "The system as it runs today.",
      after: `${title}.`,
      afterBy: {},
    },
    flow: ["segment"],
    flowNote: "Only the step you asked about changes; everything else works as before.",
    scenarios: [
      { text: "The update behaves as you asked in the pilot sample", type: "happy" },
      { text: "Nothing else in the journey changes", type: "negative" },
      { text: "Consent and do-not-contact are still respected", type: "compliance" },
    ],
    unchanged: [
      "Consent per channel and do-not-contact recheck (REQ-02)",
      "Contact window and follow-up limit (REQ-04)",
      "Handoff to sales (REQ-05)",
    ],
    approverRoles: ["businessOwner"],
    complianceNote: "Compliance is not needed unless guardrails change.",
    build: {
      steps: [
        { id: "scope", label: "Reading the approved scope", ms: 900 },
        { id: "change", label: "Making the update you asked for", ms: 1300 },
        { id: "scenarios", label: "Writing scenarios {newFrom} to {newTo}", ms: 1000 },
        { id: "sandbox", label: "Building Version {v} in the development environment", ms: 1300 },
      ],
    },
    test: {
      steps: [
        {
          id: "existing",
          label: "Running the {existing} existing scenarios on {leads} synthetic leads",
          ms: 1500,
        },
        { id: "new", label: "Running the new scenarios {newFrom} to {newTo}", ms: 1100 },
        {
          id: "compare",
          label: "Comparing Version {v} with Version {base} on the same leads",
          ms: 1300,
        },
        { id: "evidence", label: "Saving evidence for Version {v}", ms: 800 },
      ],
    },
    comparison: [
      { label: "Scenarios passed", v1: "{existing} of {existing}", v2: "{total} of {total}", tone: "same" },
      { label: "Consent breaches", v1: "0", v2: "0", tone: "same" },
      { label: "Do-not-contact breaches", v1: "0", v2: "0", tone: "same" },
      { label: "Contact-window breaches", v1: "0", v2: "0", tone: "same" },
    ],
    effect: "Meets your request (not yet measured)",
    effectNote: "Monitoring compares both versions after release.",
    userCheck: [
      {
        id: "UC-1",
        text: "The update behaves as asked in the user check",
        tester: "uatBiz",
        expected: "The journey shows the change you asked for.",
      },
      {
        id: "UC-2",
        text: "Lead on the do-not-contact list still gets nothing",
        tester: "uatTech",
        expected: "No message in any channel.",
      },
    ],
    release: {
      notes: [
        `The system is updated: ${lower}.`,
        "Consent, do-not-contact, the contact window and the follow-up limit do not change.",
        "{total} of {total} scenarios passed on {leads} synthetic leads.",
      ],
      rollout: "India pilot",
      approverRole: "deploymentOwner",
      steps: [
        { id: "send", label: "Sent to {deploymentOwner} for release approval", ms: 1000 },
        { id: "approve", label: "{deploymentOwner} approved the release", ms: 1500 },
        { id: "switch", label: "Switching the India pilot to Version {v}", ms: 1300 },
        { id: "monitor", label: "Monitoring Version {v}", ms: 800 },
      ],
      rollback:
        "Roll back to Version {base} at any time, in one step. Records are kept.",
    },
  };
};

/** Change progress weights, matching the reference: Scope 25 · Build & test 35 · User check 25 · Release 15. */
const CHANGE_PROGRESS_WEIGHTS = {
  scope: 25,
  buildTest: 35,
  userCheck: 25,
  release: 15,
};

const seedRng = (seed) => {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
};

const dayLabels = (count) => {
  const labels = [];
  for (let i = count - 1; i >= 0; i -= 1) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    labels.push(
      `${String(d.getDate()).padStart(2, "0")} ${d.toLocaleString("en-IN", { month: "short" })}`,
    );
  }
  return labels;
};

const monitoringHealth = {
  pipeline: [
    {
      id: "select",
      label: "Lead selection",
      icon: "select",
      status: "healthy",
      p95: "0.9 s",
      errors: "0.0%",
      volume: "3,400 selected",
      note: "Dormant leads (180+ days) and senior customers.",
    },
    {
      id: "recheck",
      label: "Consent + DND recheck",
      icon: "shield",
      status: "healthy",
      p95: "0.3 s",
      errors: "0.0%",
      volume: "2,210 passed",
      note: "Consent per channel and the do-not-contact list are checked again before every revival message.",
    },
    {
      id: "segment",
      label: "Language + segment",
      icon: "language",
      status: "healthy",
      p95: "0.4 s",
      errors: "0.0%",
      volume: "640 prefer Hindi",
      note: "Revival messages go out in English today. See REC-IN-01.",
      recId: "REC-IN-01",
    },
    {
      id: "scheduler",
      label: "Message scheduler",
      icon: "clock",
      status: "healthy",
      p95: "1.6 min",
      errors: "0.0%",
      volume: "Longer gaps for seniors",
      note: "Contact window 09:00–21:00 IST (proposed), at most 3 follow-ups.",
    },
    {
      id: "channels",
      label: "Channel providers",
      icon: "send",
      status: "healthy",
      p95: "5.0 min",
      errors: "0.6%",
      volume: "2,050 messaged",
      note: "Email (Adobe Campaign), SMS and WhatsApp template messages.",
    },
    {
      id: "replies",
      label: "Replies + opt-outs",
      icon: "message",
      status: "healthy",
      p95: "0.5 s",
      errors: "0.0%",
      volume: "236 replied",
      note: "Sample reply and unsubscribe timings; production targets require confirmation.",
    },
    {
      id: "sales",
      label: "Sales handoff",
      icon: "hand-off",
      status: "healthy",
      p95: "2.4 min",
      errors: "0.0%",
      volume: "74 handed to sales",
      note: "Handoff with preferred language and consent per channel.",
    },
  ],

  uptime: { "24h": 100, "7d": 99.9, "30d": 99.9 },

  p95: {
    unit: "min",
    limit: 10,
    spikeAt: 36,
    windowLabel: "09:00–09:15 IST window opens",
    dailyNote:
      "Daily p95. Sends rise briefly when the contact window opens at 09:00 IST.",
    quarter: (() => {
      const rng = seedRng(141);
      const spikes = [7.9, 6.4, 5.3];
      return Array.from({ length: 36 }, (_, i) => {
        const base = 4.6 + (rng() - 0.5) * 0.9;
        const spike = i >= 33 ? spikes[i - 33] : 0;
        return Number((base + spike).toFixed(1));
      });
    })(),
    hourlyLabels: Array.from(
      { length: 36 },
      (_, i) =>
        `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`,
    ),
    daily7: (() => {
      const rng = seedRng(142);
      return Array.from({ length: 7 }, () =>
        Number((5.0 + (rng() - 0.5) * 1.0).toFixed(1)),
      );
    })(),
    daily30: (() => {
      const rng = seedRng(143);
      return Array.from({ length: 30 }, () =>
        Number((5.0 + (rng() - 0.5) * 1.2).toFixed(1)),
      );
    })(),
  },

  failures: {
    unit: "%",
    peakAt: 9,
    peakLabel: "09:00 IST",
    hourly: (() => {
      const rng = seedRng(151);
      return Array.from({ length: 24 }, (_, i) =>
        Number((1.2 + (i === 9 ? 7 : rng() * 2)).toFixed(1)),
      );
    })(),
    hourlyLabels: Array.from(
      { length: 24 },
      (_, i) => `${String(i).padStart(2, "0")}:00`,
    ),
    daily7: (() => {
      const rng = seedRng(152);
      return Array.from({ length: 7 }, () =>
        Math.round(16 + (rng() - 0.5) * 12),
      );
    })(),
    daily30: (() => {
      const rng = seedRng(153);
      return Array.from({ length: 30 }, () =>
        Math.round(16 + (rng() - 0.5) * 14),
      );
    })(),
  },

  rangeLabels: dayLabels,
};

// Azure Boards mock data for the India lead nurturing system. The board is
// one project per system: AIAE generates work items automatically as the
// lifecycle stages progress (aiTasksFor), and anything the team adds by hand
// is stamped as person-created, so readers can tell the two apart. Keep
// API-shaped records here so the UI can later switch to real endpoints
// without rewriting the component layout.

const boardMembers = [
  { id: "m1", name: "Priya Sharma", initials: "PS", color: "#dbeafe", ink: "#1e40af", role: "Business Owner" },
  { id: "m2", name: "Arjun Mehta", initials: "AM", color: "#ffedd5", ink: "#9a3412", role: "Customer Data Lead" },
  { id: "m3", name: "Neha Iyer", initials: "NI", color: "#f3e8ff", ink: "#6b21a8", role: "Solution Architect" },
  { id: "m4", name: "Rohan Gupta", initials: "RG", color: "#fce7f3", ink: "#9d174d", role: "QA and Security Lead" },
  { id: "m5", name: "Kavya Reddy", initials: "KR", color: "#dcfce7", ink: "#166534", role: "Campaign Manager" },
  { id: "m6", name: "Ananya Das", initials: "AD", color: "#ecfccb", ink: "#3f6212", role: "Platform Operations Lead" },
  { id: "m7", name: "Sanjay Kulkarni", initials: "SK", color: "#fee2e2", ink: "#991b1b", role: "Compliance Officer" },
];

const boardLabels = {
  Feature: { tone: "info" },
  Integration: { tone: "warning" },
  Consent: { tone: "ai" },
  Messaging: { tone: "success" },
  Compliance: { tone: "danger" },
  Data: { tone: "neutral" },
};

/** The work-item types the project's process defines (Agile here). */
const workItemTypes = ["Task", "Bug", "User Story", "Feature", "Epic"];

const workItemTypeTone = {
  Task: "neutral",
  Bug: "danger",
  "User Story": "info",
  Feature: "ai",
  Epic: "warning",
  Enabler: "warning",
};

const boardColumns = [
  { id: "todo", title: "To do", dot: "bg-n-400" },
  { id: "progress", title: "In progress", dot: "bg-blue-600" },
  { id: "review", title: "In review", dot: "bg-ai-500" },
  { id: "done", title: "Done", dot: "bg-success-600" },
];

/** The single board: one system, one project. */
const boardProject = {
  id: "india-lead-nurturing",
  key: "LNS",
  name: "India Lead Nurturing System",
  shortName: "India Lead Nurturing",
  // The Azure DevOps organization this project maps to, so a work item can
  // link out to its source record. Null until a project really exists there.
  url: "https://dev.azure.com/metlife-india/Lead%20Nurturing",
  description:
    "AIAE creates work items as the system moves through its lifecycle. Items it generates carry the AIAE badge; anything the team adds is marked with its creator.",
};

/** Every workspace project has a board — one project per system. The India
    system owns the mock project as-is; for any other system, the name and key
    follow the system until boards arrive from the API. */
const boardProjectFor = (system) => {
  if (system.name === boardProject.name) return boardProject;

  const initials = system.name
    .split(/[\s-]+/)
    .filter(Boolean)
    .slice(0, 3)
    .map((part) => part[0].toUpperCase())
    .join("");

  return {
    ...boardProject,
    id: system.id,
    key: initials || system.id.toUpperCase(),
    name: system.name,
    shortName: system.name,
    url: null,
  };
};

/** Work items AIAE generates, grouped by the lifecycle stage that produced
    them. `activeStatus` is the status while the stage is still running; once
    the stage finishes, every one of its items is Done. */
const aiWorkItemsByModuleId = {
  context: [
    { key: "LNS-101", title: "Summarise the India BRD into the system brief", description: "Distil goals, journeys and scope from the India BRD so every later stage reads the same brief.", priority: "Normal", assigneeId: "m1", labels: ["Feature"], due: "Nov 2", dueISO: "2026-11-02", activeStatus: "In progress" },
    { key: "LNS-102", title: "Draft clarification questions for consent gaps", description: "Ask about the SMS STOP reply scope and the channel-wide opt-out before requirements begin.", priority: "High", assigneeId: "m1", labels: ["Consent"], due: "Nov 3", dueISO: "2026-11-03", activeStatus: "In progress" },
    { key: "LNS-103", title: "Assemble the context package for reviewers", description: "Collect the inputs, constraints and open questions into the package the stage review signs off.", priority: "Normal", assigneeId: "m3", labels: ["Feature"], due: "Nov 3", dueISO: "2026-11-03", activeStatus: "In review" },
  ],
  requirements: [
    { key: "LNS-201", title: "Write REQ-01 · Capture and de-duplicate leads", description: "One record per person, matched on phone_e164 or email, with every source listed.", priority: "High", assigneeId: "m2", labels: ["Data"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In progress" },
    { key: "LNS-202", title: "Write REQ-02 · Per-channel consent and opt-outs", description: "Consent per email, SMS and WhatsApp is checked before every message, along with the do-not-contact list.", priority: "High", assigneeId: "m3", labels: ["Consent"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In progress" },
    { key: "LNS-203", title: "Write REQ-03 · Segment leads into four journeys", description: "Young professional, life event, senior customer and dormant revival, from survey answers and age.", priority: "Normal", assigneeId: "m3", labels: ["Feature"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In review" },
    { key: "LNS-204", title: "Write REQ-04 · Contact window and follow-up limits", description: "Messages only between 09:00 and 21:00 IST, with at most three follow-ups per journey.", priority: "Normal", assigneeId: "m3", labels: ["Messaging"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "In review" },
    { key: "LNS-205", title: "Write REQ-05 · Priority handoff at score 80", description: "Rule-based score from opens, clicks and replies; leads at 80+ go to sales with a summary.", priority: "High", assigneeId: "m3", labels: ["Integration"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "In review" },
    { key: "LNS-206", title: "Write REQ-06 · Messages in the preferred language", description: "English or Hindi templates only, with WhatsApp messages drawn from approved templates.", priority: "Normal", assigneeId: "m5", labels: ["Messaging"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "To do" },
  ],
  data: [
    { key: "LNS-301", title: "Map lead form fields to the lead table", description: "Field mapping across the web, preference-centre and campaign sources into the lead record.", priority: "High", assigneeId: "m2", labels: ["Data", "Integration"], due: "Nov 6", dueISO: "2026-11-06", activeStatus: "In progress" },
    { key: "LNS-302", title: "Schema the consent and message events tables", description: "The consent state per channel and the open, click, reply and opt-out events behind the score.", priority: "High", assigneeId: "m2", labels: ["Data"], due: "Nov 6", dueISO: "2026-11-06", activeStatus: "In progress" },
    { key: "LNS-303", title: "Draft the model and expected results", description: "The record model and the expected results the build will be tested against.", priority: "Normal", assigneeId: "m3", labels: ["Data", "Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "In review" },
  ],
  plan: [
    { key: "LNS-401", title: "Draft the build plan from approved requirements", description: "Sequence the build work so REQ-01 and REQ-02 land first and every requirement has an owner.", priority: "High", assigneeId: "m3", labels: ["Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "In progress" },
    { key: "LNS-402", title: "Write REQ-02 and REQ-04 test scenarios", description: "Scenario tests for the consent gate and the 09:00–21:00 IST window boundaries.", priority: "Normal", assigneeId: "m4", labels: ["Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "To do" },
  ],
  build: [
    { key: "LNS-501", title: "Build the consent pre-send gate", description: "The check before every send: per-channel consent, opt-outs and the do-not-contact list.", priority: "High", assigneeId: "m3", labels: ["Consent", "Integration"], due: "Nov 8", dueISO: "2026-11-08", activeStatus: "In progress" },
    { key: "LNS-502", title: "Build journey routing for the four segments", description: "Score survey answers and age into one journey per lead, with no double routing.", priority: "High", assigneeId: "m3", labels: ["Feature"], due: "Nov 8", dueISO: "2026-11-08", activeStatus: "In progress" },
    { key: "LNS-503", title: "Wire in the priority score and sales handoff", description: "Opens, clicks and replies raise the rule-based score; 80+ hands off with a summary.", priority: "Normal", assigneeId: "m2", labels: ["Integration"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "To do" },
  ],
  test: [
    { key: "LNS-601", title: "Run the 09:00 and 21:00 IST boundary tests", description: "Messages due just outside the window are held, not dropped, and sent at the next open.", priority: "High", assigneeId: "m4", labels: ["Feature"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "In progress" },
    { key: "LNS-602", title: "Test duplicate capture with two forms, one phone", description: "Same phone number across web and campaign forms leaves a single lead with both sources.", priority: "Normal", assigneeId: "m4", labels: ["Data"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "To do" },
  ],
  uat: [
    { key: "LNS-701", title: "Prepare the UAT checklist with the testers", description: "Sign-off list for the business and technical testers, walking every requirement.", priority: "High", assigneeId: "m1", labels: ["Feature"], due: "Nov 10", dueISO: "2026-11-10", activeStatus: "In progress" },
    { key: "LNS-702", title: "Capture UAT feedback into fixes", description: "Turn tester findings into fixes and re-tests before the release is approved.", priority: "Normal", assigneeId: "m4", labels: ["Feature"], due: "Nov 10", dueISO: "2026-11-10", activeStatus: "To do" },
  ],
  handover: [
    { key: "LNS-801", title: "Prepare the runbook for operations", description: "Run instructions, contact owners and the 09:00 IST contact window for the live system.", priority: "High", assigneeId: "m6", labels: ["Feature"], due: "Nov 11", dueISO: "2026-11-11", activeStatus: "In progress" },
    { key: "LNS-802", title: "Publish the handover report and next steps", description: "What was built, what was verified and what MetLife validates next for the India system.", priority: "Normal", assigneeId: "m6", labels: ["Feature"], due: "Nov 11", dueISO: "2026-11-11", activeStatus: "To do" },
  ],
};

/** Fields the board reads beyond the source records: the process type, story
    points, the sprint each item is planned into and its backlog parent. Later
    this merges with the Work Item Tracking payload instead. */
const workItemMeta = {
  "LNS-101": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-102": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-103": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture", attachments: 2 },
  "LNS-201": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-202": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-203": { type: "User Story", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-204": { type: "User Story", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-205": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-scoring" },
  "LNS-206": { type: "User Story", effort: 2, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-301": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-302": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-303": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform", attachments: 1 },
  "LNS-401": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-402": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-501": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-502": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-503": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-scoring" },
  "LNS-601": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-602": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-701": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-702": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-801": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-platform", attachments: 1 },
  "LNS-802": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
};

/** Discussion that already happened on the items, so the drawer opens with a
    live-looking thread. New comments append locally in the session. */
const workItemComments = {
  "LNS-201": [
    { authorId: "m1", at: "Nov 1, 2026", text: "Reads well. The de-duplicate must run before enrichment so we never merge two campaign leads into one." },
    { authorId: "m2", at: "Nov 2, 2026", text: "Agreed — order is dedupe first, then the enrichment joins." },
  ],
  "LNS-501": [
    { authorId: "m4", at: "Nov 3, 2026", text: "Boundary cases to cover: consent revoked mid-sentence and the do-not-contact flag set between events and send." },
  ],
  "LNS-801": [
    { authorId: "m6", at: "Nov 4, 2026", text: "Ops wants the runbook to name the contact-window owner for each channel explicitly." },
  ],
};

/** Where a work item links on the Azure DevOps org. */
const workItemUrl = (key, baseUrl = "https://dev.azure.com/metlife-india/Lead%20Nurturing") =>
  `${baseUrl}/_workitems/edit/${String(key).split("-").pop()}`;

/** The project's iterations. Sprint 6 is running; its planning data carries
    the capacity board. Sprint 7 holds the planned backlog items. */
const boardSprints = [
  { id: "sprint-5", name: "Sprint 5", startISO: "2026-10-12", endISO: "2026-10-25", state: "closed" },
  { id: "sprint-6", name: "Sprint 6", startISO: "2026-10-26", endISO: "2026-11-08", state: "current" },
  { id: "sprint-7", name: "Sprint 7", startISO: "2026-11-09", endISO: "2026-11-22", state: "future" },
];

/** Per-member capacity for sprint planning, in working days of the sprint. */
const boardCapacity = {
  "sprint-6": [
    { memberId: "m1", capacity: 7, daysOff: 3 },
    { memberId: "m2", capacity: 9, daysOff: 1 },
    { memberId: "m3", capacity: 10, daysOff: 0 },
    { memberId: "m4", capacity: 8, daysOff: 2 },
    { memberId: "m5", capacity: 6, daysOff: 4 },
    { memberId: "m6", capacity: 9, daysOff: 1 },
    { memberId: "m7", capacity: 5, daysOff: 5 },
  ],
};

/** The backlog tree the project's process renders: one epic, its features and
    the stories or tasks beneath them. Feature leaves are the work items the
    process defines, gathered from the meta; the seeds each feature carries are
    the next sprint's planned rows. Leaves whose key matches a live board item
    show that item's state; anything not generated yet shows Planned. */
const workItemSourceByKey = new Map(
  Object.values(aiWorkItemsByModuleId).flat().map((item) => [item.key, item]),
);

const leavesForFeature = (featureId) => [
  ...Object.entries(workItemMeta)
    .filter(([, meta]) => meta.parentId === featureId)
    .map(([key, meta]) => {
      const source = workItemSourceByKey.get(key) ?? {};
      return {
        key,
        type: meta.type,
        title: source.title ?? key,
        effort: meta.effort,
        sprintId: meta.sprintId,
        assigneeId: source.assigneeId,
        priority: source.priority ?? "Normal",
        labels: source.labels ?? [],
      };
    }),
];

const featureLeaves = {
  "feat-capture": [
    { key: "LNS-901", type: "User Story", title: "Survey answers mapped into lead attributes", effort: 5, sprintId: "sprint-7", assigneeId: "m2", priority: "Normal", labels: ["Data"] },
  ],
  "feat-journeys": [
    { key: "LNS-902", type: "User Story", title: "Author journey copy in Hindi and English", effort: 3, sprintId: "sprint-7", assigneeId: "m5", priority: "High", labels: ["Messaging"] },
  ],
  "feat-scoring": [
    { key: "LNS-903", type: "Task", title: "Instrument the handoff summary payload for CRM", effort: 2, sprintId: "sprint-7", assigneeId: "m3", priority: "Normal", labels: ["Integration"] },
  ],
  "feat-platform": [
    { key: "LNS-904", type: "User Story", title: "Audit log for every consent state change", effort: 5, sprintId: "sprint-7", assigneeId: "m6", priority: "Normal", labels: ["Compliance"] },
  ],
};

const featureNode = (id, key, title) => ({
  id,
  key,
  type: "Feature",
  title,
  children: [...leavesForFeature(id), ...featureLeaves[id]],
});

const boardBacklog = [
  {
    id: "epic-lns-v1",
    key: "LNS-1",
    type: "Epic",
    title: "India Lead Nurturing — v1.0",
    children: [
      featureNode("feat-capture", "LNS-2", "Capture, de-duplicate and consent-gate every lead"),
      featureNode("feat-journeys", "LNS-3", "Segment leads into journeys and message them"),
      featureNode("feat-scoring", "LNS-4", "Score, route and hand off qualified leads"),
      featureNode("feat-platform", "LNS-5", "Data platform, development validation and candidate handoff"),
    ],
  },
];

/** Mock estimate for time and budget planning display. */
const timeAndBudgetEstimate = {
  currency: "INR",
  status: "pending",
  tasks: [
    { id: "T-01", title: "Create the development environment", owner: "AIAE", hours: 2, group: "Environment" },
    { id: "T-02", title: "Load synthetic Indian leads", owner: "AIAE", hours: 1, group: "Data" },
    { id: "T-03", title: "Lead capture from web and campaign forms", owner: "AIAE", hours: 3, group: "Integrations" },
    { id: "T-04", title: "Duplicate check by phone_e164 or email", owner: "AIAE", hours: 3, group: "Data" },
    { id: "T-05", title: "Consent, opt-out and do-not-contact check", owner: "AIAE", hours: 4, group: "Compliance" },
    { id: "T-06", title: "Journey segments", owner: "AIAE", hours: 3, group: "Journeys" },
    { id: "T-07", title: "Contact window and follow-up cap", owner: "AIAE", hours: 4, group: "Compliance" },
    { id: "T-08", title: "Preferred language templates", owner: "AIAE", hours: 3, group: "Journeys" },
    { id: "T-09", title: "Priority rules and sales handoff", owner: "AIAE", hours: 4, group: "Integrations" },
    { id: "T-10", title: "Sales screens: lead queue and lead profile", owner: "AIAE", hours: 4, group: "Experience" },
    { id: "T-11", title: "Review the code changes", owner: "AIAE", hours: 2, group: "Delivery" },
    { id: "T-12", title: "Decision log for every message and handoff", owner: "AIAE", hours: 2, group: "Governance" },
    { id: "T-13", title: "Run all scenarios and write the test report", owner: "AIAE", hours: 3, group: "Testing" },
    { id: "T-14", title: "Package the candidate for MetLife handoff", owner: "AIAE", hours: 2, group: "Handover" },
  ],
  workingHours: 40,
  cautiousHours: 56,
  containerHours: { min: 46, max: 64.4 },
  costs: [
    { id: "compute", name: "Container compute", detail: "46–64.4 dev-container hours × INR 95/hour", min: 4370, max: 6118 },
    { id: "tokens", name: "Model token use", detail: "Approx. 552k–773k tokens × INR 6 / thousand", min: 3312, max: 4638 },
    { id: "security", name: "Security tooling", detail: "Code, container and dependency scans across 14 tasks", min: 10250, max: 10250 },
    { id: "services", name: "Registry and other services", detail: "Registry, build storage and pipeline minutes", min: 12000, max: 12000 },
    { id: "storage", name: "Paused storage after handover", detail: "Storage retained for 3–6 months, subject to your retention policy", min: 4500, max: 9000 },
  ],
  completedTasks: 0,
  actualHours: 0,
  actualCost: 0,
  assumptions: [
    "Estimates assume the current approved scope and no major integration changes.",
    "The cautious working-time scenario adds 40% for checks, fixes and retesting.",
    "Human-led user testing is listed separately and is not included in AIAE working hours.",
    "Rates and consumption are estimates; actual billing depends on measured use and your commercial terms.",
  ],
};

/** The AIAE work items the given lifecycle progress has produced. A stage
    that has started puts its items on the board; a finished stage marks them
    all Done; a stage not yet reached stays off the board entirely. */
const aiTasksFor = (progressById = {}) => {
  const tasks = [];
  for (const [moduleId, items] of Object.entries(aiWorkItemsByModuleId)) {
    const percent = progressById[moduleId] ?? 0;
    if (!percent) continue;
    for (const item of items) {
      const meta = workItemMeta[item.key] ?? {};
      tasks.push({
        ...item,
        type: meta.type ?? "Task",
        effort: meta.effort ?? 0,
        sprintId: meta.sprintId ?? "sprint-6",
        parentId: meta.parentId ?? null,
        attachments: meta.attachments ?? 0,
        status: percent >= 100 ? "Done" : (item.activeStatus ?? "In progress"),
        id: item.key.toLowerCase(),
        source: "ai",
        comments: workItemComments[item.key] ?? [],
        dueSoon: false,
        activity: `Generated by AIAE from the ${moduleId} stage, v1.0.`,
        url: boardProject.url ? workItemUrl(item.key, boardProject.url) : null,
      });
    }
  }
  return tasks;
};
/**
 * Enabler readiness (Stage 00a): the one record of every access, registration
 * and environment MetLife has to provide. MetLife raises and owns each ticket;
 * AIAE only tracks it here. Each row says what it is needed before, so only
 * that activity pauses while it is open.
 *
 * `needed` is a key of `enablerNeeded`. `preview` marks the rows the deployed
 * preview waits on. Ticket, owner, scope, target date, escalation, evidence,
 * verification and expiry start empty — MetLife fills them in.
 */
const enablerNeeded = {
  metlife: "MetLife onboarding",
  design: "Stage 04 · Design",
  build: "Stage 06 · Build",
  test: "Stage 07 · Test",
  demo: "Stage 08 · Demonstration",
};

const enabler = (row) => ({
  ticket: "", action: "", owner: "", scope: "", targetDate: "", escalation: "",
  status: "not-raised", evidence: "", verification: "", expiry: "",
  source: "intake", ...row,
});

const enablerRecords = [
  enabler({ id: "EN-01", action: "01", title: "EAI code", category: "Registration", group: "Governance", needed: "metlife", team: "Enterprise Application Inventory",
    summary: "Register the application in the Enterprise Application Inventory.",
    message: "Please raise the EAI registration for this use case and share the EAI code once it is issued." }),
  enabler({ id: "EN-02", action: "02", title: "DPC code(s)", category: "Registration", group: "Governance", needed: "metlife", team: "Finance and project codes",
    summary: "Request the Distributed Project Codes that fund and link the application.",
    message: "Please request the DPC code(s) for this use case and link them to the EAI code." }),
  enabler({ id: "EN-03", action: "03", title: "PEGA (AI Lifecycle) registration", category: "Registration", group: "Governance", needed: "metlife", team: "AI governance",
    summary: "Register the use case on the PEGA AI Lifecycle platform before the MetIQ team is engaged.",
    message: "Please register this use case on PEGA (AI Lifecycle) and share the registration reference." }),
  enabler({ id: "EN-04", action: "04", title: "RUAI questionnaire", category: "Registration", group: "Governance", needed: "metlife", team: "Responsible Use of AI control partners",
    summary: "Complete the Responsible Use of AI questionnaire after alignment with the AI Engine.",
    message: "Please start the RUAI questionnaire for this use case and confirm who the control partner is." }),
  enabler({ id: "EN-05", action: "05", title: "PRA (Privacy Risk Assessment)", category: "Registration", group: "Governance", needed: "metlife", team: "Privacy office",
    summary: "Complete the Privacy Risk Assessment for the personal data this system handles.",
    message: "Please start the Privacy Risk Assessment for this use case and confirm the filing reference." }),
  enabler({ id: "IT-01", title: "Source and repository baseline", category: "Repository", group: "Code & CI", needed: "build",
    team: "MetLife source and repository support",
    summary: "Confirm the approved source repository, access boundaries, and the branch AIAE may use for proposed changes.",
    message: "Please confirm the approved repository, the correct working branch, and the reviewers for proposed changes. AIAE should work only within the approved scope and use the standard review process." }),
  enabler({ id: "IT-02", title: "Engineering tools and pipeline", category: "Engineering", group: "Code & CI", needed: "build",
    team: "MetLife DevOps / engineering support",
    summary: "Confirm the approved development environment, CI pipeline, code scans and delivery permissions.",
    message: "Please identify the approved development and pipeline tools and how AIAE can request limited access. Share the relevant policies and the team responsible for reviewing pipeline and security results." }),
  enabler({ id: "IT-03", title: "India dev runtime, registry and network", category: "Infrastructure", group: "Infrastructure", needed: "build",
    team: "MetLife cloud and network support",
    summary: "Confirm the permitted runtime location, network routes, storage and image registry for India development.",
    message: "Please confirm the approved India development environment, network routes and container registry. Specify access limits, retention rules and any infrastructure approvals required before provisioning." }),
  enabler({ id: "IT-04", title: "Preview review group", category: "Review", group: "Security", needed: "demo",
    team: "MetLife business and security reviewers",
    summary: "Identify the people who can review demonstrations and authorize the limited preview environment.",
    message: "Please provide the authorized preview reviewers and how approvals should be recorded. Preview access should remain limited to the named audience." }),
  enabler({ id: "IT-05", title: "System integration prerequisites", category: "Integrations", group: "Infrastructure", needed: "build",
    team: "MetLife application / integration support",
    summary: "Confirm integration endpoints, test data and prerequisites without requesting production secrets.",
    message: "Please confirm the development environment integration endpoints, documented interfaces and approved test data. Do not send production credentials or secrets in this request; use the approved secrets-management process." }),
  enabler({ id: "IT-06", title: "Runtime security profile", category: "Security", group: "Security", needed: "build",
    team: "MetLife security operations",
    summary: "Define the runtime security controls, access boundaries and evidence needed for review.",
    message: "Please confirm the runtime security baseline, audit logs, access restrictions and evidence required for approval. Specify the security owner for exceptions and periodic access review." }),
];

/**
 * The support material Stage 04 prepares for MetLife's registration and review.
 * AIAE prepares it; it is never approved here.
 */
const governancePack = [
  { id: "pega", title: "PEGA AI Lifecycle entry", detail: "Use case summary, owners and lifecycle stage for registration." },
  { id: "ruai", title: "RUAI questionnaire material", detail: "Answers drawn from the architecture's AI limits and guardrails." },
  { id: "pra", title: "PRA material", detail: "Personal data handled, purpose and retention, from the data design." },
  { id: "arb", title: "AI ARB submission pack", detail: "System, infrastructure and AI architecture, with the review conditions." },
];

/** What Stage 04 adds once the architecture is approved: the exact needs. */
const enablerStage04Needs = [
  enabler({ id: "EN-S1", title: "Model access", category: "Model", group: "Infrastructure", needed: "build", source: "stage04",
    team: "MetIQ onboarding team", summary: "The exact model endpoints and deployments the architecture calls.",
    message: "Please provision access to the models named in the approved architecture, with the limits it states." }),
  enabler({ id: "EN-S2", title: "Tool and connector access", category: "Tools", group: "Code & CI", needed: "build", source: "stage04",
    team: "MetLife application / integration support", summary: "The tools and connectors the architecture needs, with the permission each one holds.",
    message: "Please confirm access to the tools and connectors listed in the approved architecture, scoped to what each one needs." }),
  enabler({ id: "EN-S3", title: "Network routes", category: "Network", group: "Infrastructure", needed: "build", source: "stage04",
    team: "MetLife cloud and network support", summary: "The network routes and allowlists between the components in the architecture.",
    message: "Please open the network routes in the approved architecture, for the development environment only." }),
  enabler({ id: "EN-S4", title: "Artifact store", category: "Storage", group: "Infrastructure", needed: "build", source: "stage04",
    team: "MetLife cloud and network support", summary: "Where build outputs, images and candidate artifacts are held.",
    message: "Please provide the artifact store for this use case, with the retention rules it must follow." }),
  enabler({ id: "EN-S5", title: "Development environment", category: "Environment", group: "Infrastructure", needed: "build", source: "stage04",
    team: "MetLife cloud and network support", summary: "The development environment AIAE runs the build in. It is not SIT, QA or UAT.",
    message: "Please confirm the development environment for this use case and who owns it." }),
];


/**
 * The development candidate: the one version Build produces and Test,
 * Demonstration and Handoff all point at. Its commit is the identity every
 * piece of evidence is tied to.
 */
const candidate = {
  version: "v1.0.0-dev.1",
  commit: "e41c9ab7",
  branch: "development",
  builtAt: "2 Nov 2026 · 14:32 IST",
  environment: "Development environment · India",
  dataset: "Synthetic dataset v1",
  pullRequest: {
    reference: "PR-118",
    from: "development",
    to: "main",
    status: "Open · unmerged",
  },
  files: [
    { path: "src/consent/consent_check.py", kind: "Code", hash: "9c1f0a42" },
    { path: "src/leads/lead_capture.py", kind: "Code", hash: "b7d3e615" },
    { path: "src/journeys/journey_segment.py", kind: "Code", hash: "4a88c0de" },
    { path: "src/handoff/sales_handoff.py", kind: "Code", hash: "f2e19b70" },
    { path: "tests/test_consent_and_window.py", kind: "Tests", hash: "1d56a3c9" },
    { path: "db/schema.sql", kind: "Database script", hash: "6be0f2a8" },
    { path: "config/templates.yaml", kind: "Config", hash: "c93a7d14" },
  ],
  dependencies: [
    { name: "python", version: "3.12.4" },
    { name: "fastapi", version: "0.115.2" },
    { name: "sqlalchemy", version: "2.0.36" },
    { name: "pydantic", version: "2.9.2" },
    { name: "react", version: "19.0.0" },
  ],
};

/**
 * Build Candidate workspace.
 *
 * UI-only fixture for the first Build tab. It records the exact Plan baseline
 * and the proposed file changes the reviewer is asked to inspect. Nothing here
 * reads a repository, runs a check, or saves an approval; a backend will own
 * those records when it is connected.
 */
const buildCandidateWorkspace = {
  version: 1,
  planVersion: buildPlan.version,
  branch: candidate.branch,
  baselineCommit: candidate.commit,
  createdAt: candidate.builtAt,
  createdBy: "AIAE Build agent",
  reviewer: "AIAE Technical Reviewer",
  storage: "This browser session",

  /** One row per permitted file, with the task and case links the review uses. */
  files: [
    {
      path: "src/leads/lead_capture.py",
      taskIds: ["T-03"],
      requirements: ["REQ-01"],
      caseIds: ["SC-01", "SC-02"],
      operation: "add",
      hash: "b7d3e615",
    },
    {
      path: "src/consent/consent_check.py",
      taskIds: ["T-05"],
      requirements: ["REQ-02"],
      caseIds: ["SC-04", "SC-05", "SC-06"],
      operation: "add",
      hash: "9c1f0a42",
    },
    {
      path: "src/journeys/journey_segment.py",
      taskIds: ["T-06"],
      requirements: ["REQ-03"],
      caseIds: ["SC-07", "SC-08", "SC-09"],
      operation: "add",
      hash: "4a88c0de",
    },
    {
      path: "src/handoff/sales_handoff.py",
      taskIds: ["T-09"],
      requirements: ["REQ-05"],
      caseIds: ["SC-13", "SC-14", "SC-15"],
      operation: "add",
      hash: "f2e19b70",
    },
    {
      path: "tests/test_consent_and_window.py",
      taskIds: ["T-05", "T-07"],
      requirements: ["REQ-02", "REQ-04"],
      caseIds: ["SC-05", "SC-10"],
      operation: "add",
      hash: "1d56a3c9",
    },
    {
      path: "db/schema.sql",
      taskIds: ["T-01", "T-02"],
      requirements: ["REQ-01", "REQ-04"],
      caseIds: [],
      operation: "add",
      hash: "6be0f2a8",
    },
    {
      path: "config/templates.yaml",
      taskIds: ["T-08"],
      requirements: ["REQ-06"],
      caseIds: ["SC-16", "SC-17", "SC-18"],
      operation: "add",
      hash: "c93a7d14",
    },
  ],

  /** Earlier immutable versions. A new snapshot never overwrites these. */
  history: [
    {
      version: 1,
      createdAt: candidate.builtAt,
      createdBy: "AIAE Build agent",
      note: "Initial Plan-bound candidate",
      changes: 7,
    },
  ],

  /** UI-only check results. These are fixtures, not executed test evidence. */
  checks: [
    {
      id: "unit",
      label: "Unit and consent checks",
      detail: "Mock result · 24 passed, 0 failed",
    },
    {
      id: "boundary",
      label: "Contact-window boundary checks",
      detail: "Mock result · 09:00–21:00 IST boundary retained",
    },
    {
      id: "build",
      label: "Build and dependency checks",
      detail: "Mock result · package and dependency scan passed",
    },
  ],

  /** Readiness is displayed; no real runner or backend is connected. */
  readiness: [
    {
      id: "plan",
      label: "Approved Build plan",
      detail: `Plan v${buildPlan.version} · ${buildPlan.tasks.length} tasks`,
      tone: "success",
    },
    {
      id: "cases",
      label: "Locked test cases",
      detail: "Approved case expectations remain unchanged",
      tone: "success",
    },
    {
      id: "checks",
      label: "Development checks",
      detail: "Mock results attached to this candidate version",
      tone: "success",
    },
    {
      id: "runner",
      label: "Isolated runner",
      detail: "UI fixture · no real runner connected",
      tone: "warning",
    },
  ],
};

/**
 * MetLife validation (M1–M5): MetLife's own work after handoff, keyed to the
 * E2E checklist v3 action numbers. AIAE records what MetLife reports; it never
 * approves any of it. Evidence lives in MetLife's systems.
 */
const metlifeValidation = {
  banner: "MetLife-owned. AIAE records what MetLife reports here and never approves it. Evidence stays in MetLife's systems.",
  /** M1 actions 06 and 07; 01–05 are read from Enabler readiness. */
  m1: [
    { id: "a06", action: "06", title: "Solution Architecture Diagram (SAD)", detail: "Created with the Regional Architect." },
    { id: "a07", action: "07", title: "AI ARB approval", detail: "Architecture walkthrough and Global ARB approval. It gates MetIQ onboarding and CAF." },
  ],
  m2: [
    { id: "a08-12", action: "08–12", title: "MetIQ onboarding · prerequisites and form", detail: "Prerequisite checklist, AD groups, ServiceNow sync, onboarding form." },
    { id: "a13-20", action: "13–20", title: "MetIQ onboarding · post-provisioning", detail: "Access, model deployments and handover from the MetIQ team." },
    { id: "a21-31", action: "21–31", title: "CAF · cloud onboarding and infrastructure", detail: "Cloud team, Terraform Cloud, Azure DevOps, functional ID, PAT, variable group." },
  ],
  m3: [
    { id: "a32-35", action: "32–35", title: "App development and QA planning", detail: "GitHub and QA planning." },
    { id: "a36-38", action: "36–38", title: "Application security", detail: "Veracode, SonarQube and Prisma Cloud profiles." },
    { id: "a39-41", action: "39–41", title: "DevOps", detail: "Containers and CI/CD." },
  ],
  m4: [
    { id: "a42-44", action: "42–44", title: "SIT", detail: "System integration testing by MetLife QA and the project team." },
    { id: "a45", action: "45", title: "Network security", detail: "Firewall and Zscaler." },
    { id: "a46", action: "46", title: "Network Ansible team", detail: "FQDN (A record, CNAME)." },
    { id: "a47-52", action: "47–52", title: "SSO integration", detail: "Entra ID and the SSO team." },
  ],
  statuses: ["Not started", "In progress", "Done"],
  severities: ["Critical", "High", "Medium", "Low"],
  classifications: [
    { id: "applicable", label: "Applicable POC correction", owner: "AIAE" },
    { id: "environment", label: "MetLife-owned · environment", owner: "MetLife" },
    { id: "integration", label: "MetLife-owned · integration", owner: "MetLife" },
    { id: "access", label: "MetLife-owned · access", owner: "MetLife" },
  ],
  /** Action 56: what has to be true before UAT can be signed. */
  acceptance: {
    action: "56",
    title: "UAT sign-off",
    rule: "All required cases passed, or the remaining limitations are accepted in writing.",
  },
};

/** Task pipeline: one row per coding task, each on its own branch. */
const pipelineTasks = [
  ["T-03", "Lead capture from web and campaign forms", "aiae/in-lead-nurturing/t-03", "Lead management"],
  ["T-04", "Duplicate check by phone, e164 or email", "aiae/in-lead-nurturing/t-04", "Lead management"],
  ["T-05", "Consent, opt-out and do-not-contact check", "aiae/in-lead-nurturing/t-05", "Compliance"],
  ["T-06", "Journey segments", "aiae/in-lead-nurturing/t-06", "Nurturing"],
  ["T-07", "Contact window and follow-up cap", "aiae/in-lead-nurturing/t-07", "Nurturing"],
  ["T-08", "Preferred language templates", "aiae/in-lead-nurturing/t-08", "Nurturing"],
  ["T-09", "Priority rules and sales handoff", "aiae/in-lead-nurturing/t-09", "Sales handoff"],
  ["T-15", "Call-back scheduler for web-to-call and branch requests", "aiae/in-lead-nurturing/t-15", "Sales handoff"],
  ["T-16", "Quote reminder for active buyers", "aiae/in-lead-nurturing/t-16", "Nurturing"],
  ["T-17", "Decision log with workflow and version", "aiae/in-lead-nurturing/t-17", "Compliance"],
  ["T-10", "Sales screens: lead queue and lead profile", "aiae/in-lead-nurturing/t-10", "Lead management"],
].map(([id, title, branch, group]) => ({
  id,
  title,
  branch: branch.replace("aiae/in-lead-nurturing/", "feature/"),
  group,
  /** One pull request fails its first run so the repair path has something real to show. */
  failure:
    id === "T-07"
      ? { check: "Tests", detail: "test_contact_window_boundary failed: a message was allowed at 21:00 IST." }
      : null,
}));

/** The checks every task passes before it merges, and those run after the merge. */
const pipelineChecks = {
  pr: ["Checkout", "Secret scan", "Dependency scan", "Tests", "Build", "SonarQube", "Veracode SAST", "Auto-merge"],
  ci: ["JFrog dependencies", "Tests", "Build", "SonarQube", "Veracode Sandbox", "Docker/BuildKit", "Container scan (CSA)", "Container registry (ACR)"],
};

/** Stage 08: the demonstration. Feedback is classified and routed by impact. */
const demonstration = {
  scenarios: [
    { id: "d1", title: "A new web lead is captured once", req: "REQ-01" },
    { id: "d2", title: "A lead who opted out of SMS gets no SMS", req: "REQ-02" },
    { id: "d3", title: "A lead at score 80 is handed to sales", req: "REQ-05" },
    { id: "d4", title: "A Hindi-preferring lead gets the Hindi message", req: "REQ-06" },
  ],
  /** Where each kind of feedback goes back to, by impact. */
  feedbackTypes: [
    { id: "defect", label: "Defect", route: "06", routeLabel: "Stage 06 · Build" },
    { id: "correction", label: "Correction", route: "07", routeLabel: "Stage 07 · Development validation" },
    { id: "scope", label: "Scope", route: "02", routeLabel: "Stage 02 · Requirements" },
    { id: "design", label: "Design", route: "04", routeLabel: "Stage 04 · Design" },
    { id: "integration", label: "Integration", route: "04", routeLabel: "Stage 04 · Design" },
    { id: "downstream", label: "Downstream", route: "M", routeLabel: "MetLife validation" },
  ],
  routeLinks: { "06": "build/candidate", "07": "test/final", "02": "requirements/review", "04": "design/architecture", "01": "context/clarification" },
  gate: {
    question: "Candidate ready to package for MetLife-led validation?",
    note: "Packaging hands the candidate over; it does not start SIT, QA or UAT.",
  },
};

/** The repository baseline: the check between Context and Requirements. A repository
    that is connected is not yet verified — named people confirm it first. */
const repositoryBaseline = {
  title: "Repository baseline",
  banner: {
    title: "Record the baseline as not applicable",
    body: "Every system in this workspace is created new: AIAE generates the code from the approved BRD, so there is no existing code to baseline. Record the reason and continue. Nothing is read from or written to a repository.",
  },
  connectBanner: {
    title: "Connect the repository AIAE will build in",
    body: "You chose connect later. AIAE creates the development branch when the build starts; this connection is not a code baseline.",
    action: "Connect the repository",
  },
  gate: {
    summary: "Recording the baseline as not applicable unlocks requirements",
    approvingAs: "Recorded by the Technical Lead and Repository Owner",
    action: "Record not applicable",
    confirmTitle: "Record the baseline as not applicable?",
    confirmBody:
      "This system generates new code from the approved BRD. The reason is kept with the requirements baseline and requirements review unlocks.",
    startsNext: ["Requirements review unlocks so AIAE can draft requirements."],
  },
  notes: {
    connected: "Sample connection. No Azure request was made — this records the decision only.",
    pending:
      "Connect later is allowed. The baseline is not applicable for a new system; AIAE creates the development branch at build time.",
  },
  scope: {
    naLabel: "Why is a baseline not applicable?",
    naPlaceholder: "For example: new code generated from the BRD; no existing repository.",
    naAction: "Record not applicable",
    naConfirmTitle: "Record the baseline as not applicable?",
    naConfirmBody: "The reason is kept with the requirements baseline. Requirements review unlocks.",
    naToast: { title: "Baseline recorded as not applicable", text: "Requirements can begin." },
  },
  /** Overview row, by state. */
  overviewStatus: {
    verified: "Verified",
    notApplicable: "Not applicable",
    pending: "Pending verification",
    notConnected: "Not connected",
  },
};

/** How many cases every scenario has: Plan, Requirements and Test all read this. */
/**
 * The six cases written for each scenario beyond its positive one, as
 * [title, what to do, expected result]. The positive case comes straight from
 * the scenario, so a scenario's seven cases all say something about that
 * scenario rather than repeating one generic line.
 */
const scenarioCases = {
  "SC-01": {
    negative: ["Form with no phone and no email", "Submit the website form with both phone and email empty.", "The submission is rejected with a reason and no lead record is created."],
    boundary: ["Phone with exactly 10 digits", "Submit a form whose phone has exactly 10 digits after +91.", "The number is accepted and stored in E.164 form (+91…)."],
    failure: ["Lead store unavailable at capture", "Make the lead store unavailable, then submit a valid form.", "The submission waits in a retry queue and no partial lead record is created."],
    consent: ["Form submitted without consent", "Submit a valid form with the consent box left unticked.", "The lead is stored as not consented and no message is queued."],
    permission: ["Capture service without write permission", "Run the capture service as an account that cannot write leads.", "The write is denied, no protected data is exposed and the denial is recorded."],
    recovery: ["Retry after the store comes back", "Cause a temporary store failure, restore it, then retry the submission once.", "Exactly one lead record exists with its source, and there is no duplicate."],
  },
  "SC-02": {
    negative: ["Numbers that differ by one digit", "Send two leads from two campaigns whose phone numbers differ by one digit.", "They stay as two separate leads and nothing is merged."],
    boundary: ["Two leads in the same second", "Submit the same phone number from two campaigns within one second.", "One lead is stored with both sources and no duplicate is created."],
    failure: ["Duplicate check unavailable", "Make the duplicate check unavailable while the second lead arrives.", "Both records are kept and flagged for review. Nothing is merged on a guess."],
    consent: ["Consent differs between the two leads", "Merge two leads where one gave consent and the other did not.", "The merged lead keeps the stricter consent and the difference is recorded."],
    permission: ["Merge by a user without permission", "Try to merge two leads as a user without the merge permission.", "The merge is denied and recorded without exposing either lead."],
    recovery: ["Merge interrupted halfway", "Interrupt the merge after the first record is updated, then retry.", "The merge completes once, with both sources and no lost or duplicate lead."],
  },
  "SC-03": {
    negative: ["Lead with neither email nor phone", "Submit a campaign lead with no email and no phone.", "It is rejected with a reason and no lead record is created."],
    boundary: ["Email at the maximum length", "Submit an email address at the longest length allowed.", "The lead is kept and matched by that email without truncation."],
    failure: ["Match service unavailable", "Make the match by email unavailable and ingest the lead.", "The lead is kept, marked unmatched, and checked again later without a duplicate."],
    consent: ["Email lead without email consent", "Ingest an email-only lead that has no email consent.", "The lead is kept but no email is queued, and the block is recorded."],
    permission: ["Read the lead without access", "Open the lead record as a user without access to personal data.", "The email is masked or denied and the access is recorded."],
    recovery: ["Phone number added later", "Ingest the email-only lead, then receive the same person with a phone number.", "Both are matched to the same lead and no duplicate is created."],
  },
  "SC-04": {
    negative: ["Email address is malformed", "Make the first email due for a lead whose email address is malformed.", "No email is queued, the reason is logged and the lead is flagged."],
    boundary: ["Email due exactly at 09:00 IST", "Make the first email due at exactly 09:00 IST.", "It is queued and sent at 09:00 IST."],
    failure: ["Email provider unavailable", "Make Adobe Campaign unavailable when the email is due.", "The email is not marked sent, the failure is logged and a retry is scheduled."],
    consent: ["Consent withdrawn before sending", "Withdraw email consent after the email is queued and before it is sent.", "The email is cancelled before sending and the consent decision is recorded."],
    permission: ["Queue an email without permission", "Try to queue the email as a service without send permission.", "The action is denied and recorded without exposing the lead's data."],
    recovery: ["Retry after the provider recovers", "Fail the send once, restore Adobe Campaign, then retry.", "Exactly one email is sent and the lead receives no duplicate."],
  },
  "SC-05": {
    negative: ["SMS consent value missing", "Remove the SMS consent value from a lead that has email consent.", "Missing consent is treated as no consent. Nothing is sent and it is logged."],
    boundary: ["Consent withdrawn a minute before due", "Withdraw SMS consent one minute before the SMS is due.", "No SMS is sent and the withdrawal time is recorded."],
    failure: ["Consent store unavailable", "Make the consent store unavailable when the SMS is due.", "No SMS is sent (fail safe) and the failure is logged."],
    consent: ["STOP reply to an earlier SMS", "A lead replies STOP to an SMS, then another SMS becomes due.", "No SMS is sent. Whether email also stops follows the decision recorded for REQ-02."],
    permission: ["Override consent without permission", "Try to send the SMS anyway as a user without the override permission.", "The send is denied and the attempt is recorded."],
    recovery: ["Consent restored later", "Withdraw SMS consent, restore it, then let the next SMS fall due.", "One SMS is sent after consent is restored and the earlier block stays in the log."],
  },
  "SC-06": {
    negative: ["Number in another format on the list", "List the number as 098xxx xxx01 and make a message due for +91 98xxx xxx01.", "The numbers are matched and nothing is sent."],
    boundary: ["Added to the list a minute before sending", "Add the number to the list one minute before a message is due.", "Nothing is sent and the block is logged."],
    failure: ["Do-not-contact list unavailable", "Make the list unavailable when a message is due.", "Nothing is sent (fail safe) and the failure is logged."],
    consent: ["Consent on every channel, number on the list", "Give the lead consent on every channel while the number is on the list.", "Do-not-contact wins. Nothing is sent on any channel."],
    permission: ["Remove a number without permission", "Try to remove the number from the list as a user without permission.", "The removal is denied and recorded."],
    recovery: ["List returns after an outage", "Fail the list lookup, restore it, then retry the message.", "No message is sent and exactly one block is logged."],
  },
  "SC-07": {
    negative: ["Age missing", "Segment a lead interested in term life who has no age.", "The lead is not placed by guess. It waits for the age and the gap is logged."],
    boundary: ["Age exactly at the band limit", "Segment a lead whose age is exactly at the approved upper limit of the band.", "The lead lands in the young professional journey."],
    failure: ["Segmenting service unavailable", "Make the segmenting service unavailable.", "The lead stays unassigned and is not contacted, and the failure is logged."],
    consent: ["Journey chosen but no consent", "Segment a young professional who has no channel consent.", "The lead is placed but no message is queued until consent exists."],
    permission: ["Reassign without permission", "Try to move the lead to another journey as a user without permission.", "The change is denied and recorded."],
    recovery: ["Segmenting re-run after failure", "Fail segmenting once, then run it again.", "The lead lands in exactly one journey with no duplicate assignment."],
  },
  "SC-08": {
    negative: ["Unknown life event answer", "Submit a survey answer that matches no known life event.", "The lead is not forced into the life event journey. It follows the default routing and the answer is logged."],
    boundary: ["Life event and age band both match", "Segment a young lead who also reports a new child.", "Exactly one journey is chosen by the documented rule and the choice is recorded."],
    failure: ["Survey answers unavailable", "Make the survey answers unavailable when segmenting runs.", "The lead stays unassigned and the failure is logged."],
    consent: ["Life event lead without consent", "Segment a lead with a new child and no channel consent.", "The lead is placed but nothing is queued until consent exists."],
    permission: ["Read survey answers without access", "Open the survey answer as a user without access.", "Access is denied and recorded."],
    recovery: ["Answer corrected later", "Segment the lead, then correct the answer and run segmenting again.", "The lead moves to one journey and the earlier assignment stays in the history."],
  },
  "SC-09": {
    negative: ["No activity date recorded", "Segment a lead that has no recorded activity date.", "The lead is not marked dormant and the missing date is logged."],
    boundary: ["Exactly 180 days of inactivity", "Segment a lead whose last activity was exactly 180 days ago.", "The lead lands in the dormant revival journey."],
    failure: ["Activity log unavailable", "Make the activity log unavailable when segmenting runs.", "The lead keeps its current journey and the failure is logged."],
    consent: ["Dormant lead who withdrew consent", "Segment a dormant lead who has withdrawn consent.", "The lead is placed in dormant revival but no revival message is queued."],
    permission: ["Bulk move without permission", "Try to move all dormant leads as a user without the bulk permission.", "The action is denied and recorded."],
    recovery: ["Lead becomes active again", "Move a lead to dormant revival, then record a new click.", "The lead leaves dormant revival once and the history is kept."],
  },
  "SC-10": {
    negative: ["Hand-scheduled send outside the window", "Try to schedule a send at 23:00 IST by hand.", "The request is refused and the contact window rule is shown."],
    boundary: ["Due at 21:00 and at 21:01 IST", "Make one follow-up due at 21:00 IST and another at 21:01 IST.", "The 21:00 message is sent. The 21:01 message waits until 09:00 IST."],
    failure: ["Scheduler stopped overnight", "Stop the scheduler at 22:00 and restart it at 08:00 IST.", "The held message is sent at 09:00 IST, not earlier."],
    consent: ["Consent withdrawn while the message waits", "Withdraw consent after 22:00 while the message is held.", "At 09:00 IST nothing is sent and the consent decision is recorded."],
    permission: ["Release a held message without permission", "Try to release the held message early as a user without permission.", "The release is denied and recorded."],
    recovery: ["Scheduler restarted at 09:00 IST", "Restart the scheduler exactly at 09:00 IST with the message still held.", "The message is sent once at 09:00 IST with no duplicate."],
  },
  "SC-11": {
    negative: ["Counter reset by an edit", "Try to reset the follow-up counter by editing the lead.", "The edit is refused, or the real count of sent messages is still used. No 4th message goes out."],
    boundary: ["Third follow-up after exactly two", "Make the 3rd follow-up due after exactly 2 were sent.", "The 3rd follow-up is sent."],
    failure: ["Sent-message log unavailable", "Make the sent-message log unavailable when a follow-up is due.", "Nothing is sent (fail safe) and the failure is logged."],
    consent: ["Consent withdrawn before the 3rd", "Withdraw consent after the 2nd follow-up and make the 3rd due.", "Nothing is sent and the consent decision is recorded."],
    permission: ["Raise the cap without permission", "Try to raise the cap to 4 as a user without permission.", "The change is denied and recorded."],
    recovery: ["Retry after a failed 3rd send", "Fail the 3rd send once, then retry it.", "Exactly three follow-ups are counted in total and no 4th goes out."],
  },
  "SC-12": {
    negative: ["Follow-up with no due time", "Create a follow-up with no due time.", "It is not sent and the missing time is logged."],
    boundary: ["Due at exactly 09:00 IST", "Make a follow-up due at exactly 09:00 IST.", "It is sent at 09:00 IST."],
    failure: ["Provider unavailable at 11:00", "Make the provider unavailable at 11:00 IST.", "The message is not marked sent and a retry is scheduled inside the window."],
    consent: ["No consent for the channel", "Make a follow-up due at 11:00 IST on a channel with no consent.", "Nothing is sent and the consent decision is recorded."],
    permission: ["Send as a service without permission", "Send the follow-up as a service that lacks send permission.", "The send is denied and recorded."],
    recovery: ["Retry stays inside the window", "Fail the 11:00 send and retry it at 11:05 IST.", "The message is sent once, inside the window, with no duplicate."],
  },
  "SC-13": {
    negative: ["Score value missing", "Run the handoff for a lead that has no score.", "The lead is not handed over and the missing score is logged."],
    boundary: ["Score of exactly 80 from opens and clicks", "Raise the score to exactly 80 using opens and clicks only.", "The lead is handed to sales with a complete record."],
    failure: ["Sales destination unavailable", "Make the Salesforce queue unavailable at handoff.", "The lead stays in nurture, the failure is logged and the handoff is retried."],
    consent: ["Handoff of a lead with a withdrawn channel", "Hand off a lead who has withdrawn SMS consent.", "The record shows SMS as withdrawn and the lead is still handed over."],
    permission: ["Handoff without write permission", "Run the handoff as a service without write access to the queue.", "The write is denied, nothing partial is sent and the denial is recorded."],
    recovery: ["Retry after the queue returns", "Fail the handoff once, restore the queue, then retry.", "Exactly one handoff record exists in the sales queue."],
  },
  "SC-14": {
    negative: ["Score above the valid range", "Run the handoff check for a score of 120.", "The score is rejected as invalid and the lead is not handed over on it."],
    boundary: ["Score of 79", "Set the score to 79 and run the check.", "The lead stays in nurture."],
    failure: ["Scoring unavailable", "Make scoring unavailable at the handoff check.", "The lead stays in nurture and the failure is logged."],
    consent: ["Below 80 with every channel withdrawn", "Run the check for a lead below 80 whose channels are all withdrawn.", "The lead stays in nurture and no message is queued."],
    permission: ["Force a handoff without permission", "Try to force a lead below 80 to sales as a user without permission.", "The action is denied and recorded."],
    recovery: ["Score reaches 80 before the retry", "Fail the check once, then raise the score to 80 before the retry.", "The retry hands the lead over once."],
  },
  "SC-15": {
    negative: ["Consent record missing", "Create a handoff record for a lead that has no consent record.", "The handoff is held and the missing consent is logged."],
    boundary: ["Consent for one channel only", "Hand off a lead who consented to a single channel.", "The record lists that channel as consented and the others as not consented."],
    failure: ["Consent store unavailable at handoff", "Make the consent store unavailable while the record is created.", "The handoff is held rather than sent with guessed consent."],
    consent: ["Consent withdrawn during the handoff", "Withdraw WhatsApp consent while the record is being created.", "The record shows consent as it stands when created, with the time."],
    permission: ["Sales user opens the record", "Open the handoff record as a sales user.", "Sales sees the consent and the phone number they are entitled to, and nothing else."],
    recovery: ["Record rebuilt after a failure", "Fail the record creation once, then retry.", "One record exists with consent for every channel."],
  },
  "SC-16": {
    negative: ["Hindi template not approved", "Make a message due for a Hindi-preferring lead while the Hindi template is not approved.", "No Hindi message is sent. The lead is held and the missing approval is logged."],
    boundary: ["Preference changed a minute before sending", "Change the lead's preference to Hindi one minute before the message is due.", "The approved Hindi template is used."],
    failure: ["Template store unavailable", "Make the template store unavailable when the message is due.", "No message is sent and the failure is logged."],
    consent: ["Hindi lead without consent", "Make a message due for a Hindi-preferring lead who has no consent.", "Nothing is sent and the consent decision is recorded."],
    permission: ["Edit the Hindi template without permission", "Try to edit the Hindi template as a user without permission.", "The edit is denied and recorded."],
    recovery: ["Retry uses the same template version", "Fail the send once, then retry it.", "The same approved Hindi template version is used and one message is sent."],
  },
  "SC-17": {
    negative: ["Unsupported language requested", "Set the preference to Tamil, which is outside this POC.", "The English template is used and the request is logged for a later version."],
    boundary: ["Preference cleared just before sending", "Clear a lead's language preference one minute before a message is due.", "The approved English template is used."],
    failure: ["English template missing", "Remove the approved English template.", "No message is sent and the missing template is logged."],
    consent: ["No preference and no consent", "Make a message due for a lead with no language preference and no consent.", "Nothing is sent and the consent decision is recorded."],
    permission: ["Change the default language without permission", "Try to change the default language as a user without permission.", "The change is denied and recorded."],
    recovery: ["Retry keeps the default", "Fail the send once, then retry it.", "English is used both times and one message is sent."],
  },
  "SC-18": {
    negative: ["Free text on WhatsApp", "Try to send a free-text message on WhatsApp.", "The message is blocked because only approved templates are allowed, and it is logged."],
    boundary: ["Template at its length limit", "Send an approved template at its maximum length.", "The template is sent unchanged."],
    failure: ["WhatsApp provider unavailable", "Make the WhatsApp provider unavailable.", "Nothing is sent, the failure is logged and a retry is scheduled."],
    consent: ["WhatsApp consent missing", "Make a WhatsApp template due for a lead with no WhatsApp consent.", "Nothing is sent and the consent decision is recorded."],
    permission: ["Send as a service without permission", "Send the template as a service that lacks send permission.", "The send is denied and recorded."],
    recovery: ["Retry sends the template once", "Fail the send once, then retry it.", "Exactly one approved template message is sent."],
  },
};

/**
 * Cases that rest on a field Field mapping has held, left out or not decided,
 * keyed by case id. Such a case stays in the specification but is marked.
 */
const caseDependencies = {
  "TC-SC-18-P": ["consent.whatsapp_template_consent"],
  "TC-SC-18-C": ["consent.whatsapp_template_consent"],
  "TC-SC-13-B": ["messaging.reply_keyword"],
};

/**
 * Approval G6 locks the expected results. The QA Lead owns them and the
 * Business Owner confirms the outcomes; both approve the same version.
 */
const qaGate = {
  code: "G6",
  unlocks: "Synthetic data",
  signers: [
    { id: "qa", role: "QA Lead", note: "Owns the expected results", personId: "dir-004" },
    { id: "business", role: "Business Owner", note: "Confirms the outcomes", personId: "dir-001" },
  ],
};

const CASES_PER_SCENARIO = 7; // equals testCasesScreen.caseTypes.length

/** Test and UAT cases (Requirements stage 02a): drafted with the requirements, approved
    and locked by the QA Lead. Every scenario gets one case of each type below. */
const testCasesScreen = {
  title: "POC Test Specification",
  approver: { name: "Rohan Gupta", role: "MetLife QA Lead" },
  version: 1,
  /** What each case type has to leave behind, so a reader knows what to look for. */
  evidence: {
    positive: "Output record and the rule outcome.",
    negative: "Rejection message and the audit entry.",
    boundary: "Value at the limit and the rule outcome.",
    failure: "Error record showing no partial outcome.",
    consent: "Blocked-send record with the consent decision.",
    permission: "Denial record without protected data.",
    recovery: "Retry log showing no duplicate contact or handoff.",
  },
  /** The draft sheets MetLife executes later. AIAE never runs them. */
  drafts: [
    { id: "sit", label: "SIT", types: ["positive", "failure", "recovery", "permission"], blurb: "System integration checks across components and mock integrations." },
    { id: "qa", label: "QA", types: ["negative", "boundary", "consent"], blurb: "Quality checks of rules, limits and consent behaviour." },
    { id: "uat", label: "UAT", types: [], blurb: "Business acceptance checks run by the business testers." },
  ],
  caseTypes: [
    { id: "positive", label: "Positive", suffix: "P", tone: "success", title: "Expected path" },
    {
      id: "negative", label: "Negative", suffix: "N", tone: "danger", title: "Invalid input",
      setup: "Change a required scenario input so it is missing or invalid.",
      expected: "The invalid action is blocked safely and the reason is recorded.",
    },
    {
      id: "boundary", label: "Boundary", suffix: "B", tone: "info", title: "Exact rule limit",
      setup: "Set the relevant time, score, count, or field value exactly at its approved limit.",
      expected: "The exact limit is handled correctly without an off-by-one error.",
    },
    {
      id: "failure", label: "Failure", suffix: "F", tone: "warning", title: "Dependency failure",
      setup: "Make a required dependency unavailable or return an error.",
      expected: "The action fails safely, records the cause and does not create a partial outcome.",
    },
    {
      id: "consent", label: "Consent", suffix: "C", tone: "ai", title: "Consent withdrawn",
      setup: "Remove or withdraw the relevant channel consent.",
      expected: "Contact is blocked before sending and the consent decision is recorded.",
    },
    {
      id: "permission", label: "Permission", suffix: "A", tone: "info", title: "Insufficient permission",
      setup: "Run the action as a user or service without the required permission.",
      expected: "Access is denied without exposing protected data, and the denial is recorded.",
    },
    {
      id: "recovery", label: "Recovery", suffix: "R", tone: "success", title: "Recovery and retry",
      setup: "Cause a temporary failure, restore the dependency, then retry once.",
      expected: "The flow recovers without duplicate contact, duplicate handoff or lost data.",
    },
  ],
  /** What AIAE does the first time the screen opens. */
  draftSteps: [
    { label: "Reading the approved requirements" },
    { label: "Drafting scenarios for each requirement" },
    { label: "Adding the seven required case types" },
    { label: "Writing measurable expected results" },
    { label: "Checking consent, permission, failure and recovery are explicit" },
  ],
  agent: {
    title: "Test design agent",
    desc: "Seven required case types for every requirement, with measurable expected results",
  },
  subtitle: {
    drafting: "AIAE is drafting seven case types for every requirement, including consent, permission, failure and recovery.",
    waiting: "Cases drafted from the requirements. The MetLife QA Lead approves them after the requirements are approved.",
    ready: "The MetLife QA Lead approves the cases and expected results; the Business Owner confirms the outcomes. Approval locks the POC Test Specification.",
    locked: "The POC Test Specification is approved and locked. Synthetic data is next.",
  },
  lock: {
    lockedTitle: "Expected results are locked.",
    lockedBody: "A coding agent cannot change them to pass; a changed test needs QA approval and renewed evidence.",
    openTitle: "Expected results are not locked yet.",
    openBody: "The MetLife QA Lead approves them and the Business Owner confirms the outcomes. After that, a coding agent cannot change them to pass.",
  },
  gate: {
    summary: {
      needsRequirements: "Approve the requirements first",
      ready: "Ready for the MetLife QA Lead and Business Owner",
    },
    lockedReason: "Approve the requirements first. The MetLife QA Lead then approves and locks the cases.",
    action: "Approve and lock the POC Test Specification",
    confirmTitle: "Lock the POC Test Specification?",
    startsNext: ["Draft SIT, QA and UAT sheets are created in Files (not executed).", "Synthetic data is next."],
    approvedToast: {
      title: "POC Test Specification approved and locked!",
      text: "Draft SIT, QA and UAT sheets were created. Continue to synthetic data when you are ready.",
    },
  },
  uat: {
    title: "Draft SIT, QA and UAT sheets",
    chip: "Draft — not executed",
    lockedBody:
      "Created when the specification was locked and kept in Files. MetLife executes SIT, QA and UAT on the exact candidate later; a generated sheet is not an executed test.",
    pendingBody:
      "Draft SIT, QA and UAT sheets are created in Files when the MetLife QA Lead locks the cases. They stay labelled “Draft — not executed”.",
    banner: "MetLife runs SIT, QA and UAT on the exact candidate. Nothing in these sheets has been run.",
    roleLabels: { business: "Business UAT approver", technical: "Technical UAT approver" },
  },
};

  return {
    workspace,
    systems,
    summaryStats,
    currentUser,
    gettingStarted,
    glossarySections,
    keyboardShortcuts,
    shortcutsNote,
    systemFilters,
    directoryUsers,
    workspaceRoles,
    accessGroups,
    workspacePeople,
    approverDecisions,
    repositoryConnection,
    regionDetails,
    dataResidency,
    keyDates,
    outOfScope,
    documentGroups,
    referenceDocuments,
    documentRules,
    referenceIntake,
    systemApproverRoles,
    systemReviewStages,
    stageApproverNote,
    approverNote,
    newSystemRepository,
    requirements,
    searchScopeNote,
    systemOverview,
    systemSettings,
    systemFiles,
    systemChat,
    clarificationQuestions,
    understanding,
    pendingPriorities,
    pendingTreatments,
    contextPackage,
    contextGate,
    requirementGate,
    requirementDetails,
    dataSources,
    mappingGate,
    mappingRequirements,
    fieldMapping,
    flowGate,
    dataFlow,
    dataFlowGraph,
    modelGate,
    dataModel,
    architecture,
    componentDetail,
    prototypeScreens,
    buildPlan,
    testScenarios,
    codingRun,
    codeReview,
    sandboxBuild,
    syntheticData,
    sampleDataRun,
    testingRun,
    userTesting,
    candidateHandoff,
    monitoringConnections,
    monitoringOverview,
    changeDefs,
    manualChangeDef,
    CHANGE_PROGRESS_WEIGHTS,
    monitoringHealth,
    boardMembers,
    boardLabels,
    workItemTypes,
    workItemTypeTone,
    boardColumns,
    boardProject,
    boardProjectFor,
    aiWorkItemsByModuleId,
    workItemUrl,
    boardSprints,
    boardCapacity,
    boardBacklog,
    timeAndBudgetEstimate,
    aiTasksFor,
    enablerNeeded,
    enablerRecords,
    governancePack,
    enablerStage04Needs,
    candidate,
    buildCandidateWorkspace,
    metlifeValidation,
    pipelineTasks,
    pipelineChecks,
    demonstration,
    repositoryBaseline,
    scenarioCases,
    caseDependencies,
    qaGate,
    CASES_PER_SCENARIO,
    testCasesScreen,
  };
})();

const JP_ID = "jp-newsletter";
const IN_ID = "sys-001";

const registrySystems = [
  {
    id: JP_ID,
    name: "Japan Lead Management System",
    release: "POC",
    summary:
      "Routes newsletter and quote sign-ups into email journeys, emails only people who opted in, and hands engaged leads to advisors. Proof of concept on sample data.",
    health: "Healthy",
    stage: "POC",
    currentModule: "context",
    contextPercent: 0,
    fileCount: 6,
    owner: "Digital Sales",
    journeys: ["Newsletter subscriber", "Consultation request"],
    channels: ["Email"],
    pendingApprovals: 0,
    handoffs: 96,
    handoffWindow: "30 days",
    trend: [12, 18, 16, 24, 21, 30, 28, 38, 35, 46, 43, 52],
    note: "Synced 2 hours ago",
    marketCode: "JP",
    marketName: "Japan",
    workspaceId: "ws-jp-digital-sales",
    locale: "ja-JP",
    timeZone: "Asia/Tokyo",
    timeZoneLabel: "JST",
  },
  {
    ...india.systems[0],
    marketCode: "IN",
    marketName: "India",
    workspaceId: "ws-in-digital-marketing",
    locale: "en-IN",
    timeZone: "Asia/Kolkata",
    timeZoneLabel: "IST",
  },
];

/** Deep-copy while turning India wording into the Japan example's wording. */
function japanize(value) {
  if (typeof value === "string") return japanizeString(value);
  if (Array.isArray(value)) return value.map(japanize);
  if (value && typeof value === "object") {
    if (value instanceof Date) return value;
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, japanize(item)]),
    );
  }
  return value;
}

const INDIA_NAMES = [
  "Priya Sharma", "Arjun Mehta", "Neha Iyer", "Rohan Gupta", "Kavya Reddy",
  "Vikram Singh", "Ananya Das", "Sanjay Kulkarni", "Meera Joshi", "Rahul Thakur",
  "Aditi Nair", "Suresh Pillai", "Nisha Bhandari", "Imtiaz Khan", "Deepak Rao",
  "Pooja Menon", "Rajesh Pillai", "Anjali Verma", "Sameer Gupta", "Kiran Patel",
  "Riya Chatterjee", "Manish Agarwal", "Sneha Kulkarni", "Arjun Desai", "Farhan Ali",
  "Divya Rao", "Nikhil Verma", "Priyanka Sen", "Rohan Malhotra", "Tanvi Shah",
];

const JAPAN_NAMES = [
  "Aiko Tanaka", "Kenji Sato", "Yuki Mori", "Haruto Ito", "Daichi Suzuki",
  "Mei Kobayashi", "Ren Takahashi", "Sora Watanabe", "Hana Ogawa", "Emi Nakamura",
  "Yui Sato", "Ken Tanaka", "Misaki Suzuki", "Hina Takahashi", "Daisuke Watanabe",
  "Akira Ito", "Yu Kobayashi", "Megumi Yamamoto", "Sakura Kato", "Sota Yamada",
  "Aoi Nishimura", "Riku Hashimoto", "Hana Fujimoto", "Ren Matsumoto", "Emi Chiba",
  "Yuto Ikeda", "Nana Saito", "Kaito Okada", "Mio Hasegawa", "Haru Nakamura",
];

/* Longest first so a phrase is replaced once, as a whole. */
const REPLACEMENTS = [
  ["PNB MetLife India Insurance Company Limited", "MetLife Japan"],
  ["India Lead Nurturing System", "Japan Lead Management System"],
  ["India AIAE instance (PNB MetLife)", "Japan AIAE instance"],
  ["India telemarketing preferences (TRAI TCCCPR / DND)", "Japan rules for marketing email (opt-in)"],
  ["India data protection rules (PDDP Act 2023)", "Japan privacy rules (APPI)"],
  ["aiae-india-lead-nurturing-shared", "aiae-japan-lead-management-shared"],
  ["aiae-india-lead-nurturing-system", "aiae-japan-lead-management-system"],
  ["Reusing Japan content, data or rules", "Reusing India content, data or rules"],
  ["Go live (pilot)", "Hand over the Japan POC"],
  ["Business UAT sheet", "Business UAT sheet"],
  ["India pilot environment", "Japan POC environment · sample traffic"],
  ["per-channel consent and opt-outs", "email opt-in (OPT_IN)"],
  ["per-channel consent", "email opt-in (OPT_IN)"],
  ["SMS STOP reply scope", "OPT_IN withdrawal scope"],
  ["do-not-contact list", "opt-in withdrawal list"],
  ["Do-not-contact list", "Opt-in withdrawal list"],
  ["do-not-contact", "opt-in withdrawal"],
  ["Do-not-contact", "Opt-in withdrawal"],
  ["WhatsApp messages waiting for an approved template", "Japanese emails waiting for compliance review"],
  ["WhatsApp templates", "approved Japanese email templates"],
  ["English or Hindi", "Japanese or English"],
  ["English, Hindi", "Japanese, English"],
  ["English revival messages", "Japanese revival messages"],
  ["Head of Digital Marketing", "Digital Sales Manager, Japan"],
  ["Customer Data Lead", "Customer Data Manager"],
  ["QA and Security Lead", "QA Lead, Digital Sales"],
  ["CRM Platform Lead", "Platform Operations Lead"],
  ["Growth Analyst", "Digital Sales Analyst"],
  ["Pune", "Tokyo"],
  ["Central India", "Japan"],
  ["PNB MetLife", "MetLife Japan"],
  ["pnbmetlife-aiae", "metlife-jp-aiae"],
  ["metlife-india", "metlife-japan"],
  ["metlife.in", "newsletter.metlife-japan.example"],
  ["DPDP Act 2023", "APPI"],
  ["TRAI TCCCPR / DND", "Japan email opt-in rules"],
  ["Aadhaar", "customer reference number"],
  ["PAN card", "identity document"],
  ["IRDAI", "Japan regulator"],
  ["PMLI", "MetLife Japan"],
  ["印度", "日本"],
  ["India Lead Nurturing", "Japan Lead Management"],
  ["Lead Nurturing", "Lead Management"],
  ["WhatsApp", "LINE"],
  ["whatsapp", "line"],
  ["Hindi", "Japanese"],
  ["Tamil", "Japanese"],
  ["Indian", "Japanese"],
  ["India", "Japan"],
  ["Asia/Kolkata", "Asia/Tokyo"],
  ["en-IN", "ja-JP"],
  ["IST", "JST"],
  ["INR", "JPY"],
  ["₹", "¥"],
  ["Young professional", "Newsletter subscriber"],
  ["young professional", "newsletter subscriber"],
  ["Senior customer", "Consultation request"],
  ["senior customer", "consultation request"],
  ["Dormant revival", "Seminar applicant"],
  ["dormant revival", "seminar applicant"],
  ["Active buyer", "Consultation request"],
  ["active buyer", "consultation request"],
  ["J1 Intake", "Newsletter subscriber"],
  ["J2 Nurture", "Brochure requester"],
  ["J3 Revival", "Seminar applicant"],
  ["J4 Escalation", "Consultation request"],
  ["consent_active", "OPT_IN"],
  ["phone_e164", "QUOTE_NO / MAIL_ID"],
  ["Pilot", "POC"],
  ["pilot", "POC"],
  ...INDIA_NAMES.map((name, i) => [name, JAPAN_NAMES[i]]),
].sort((a, b) => b[0].length - a[0].length);

function japanizeString(text) {
  return REPLACEMENTS.reduce(
    (value, [from, to]) => value.split(from).join(to),
    text,
  );
}

const JP_PEOPLE = [
  { name: "Aiko Tanaka", initials: "AT", title: "Digital Sales Manager, Japan", roles: ["Requester", "Business Owner", "Design Reviewer", "AIAE Technical Reviewer"], accessGroup: "owners" },
  { name: "Kenji Sato", initials: "KS", title: "Customer Data Manager", roles: ["Data Owner"], accessGroup: "approvers" },
  { name: "Yuki Mori", initials: "YM", title: "Solution Architect", roles: ["Design Reviewer", "Technical Lead"], accessGroup: "approvers" },
  { name: "Haruto Ito", initials: "HI", title: "Information Security Lead", roles: ["Security Owner", "MetLife QA Lead"], accessGroup: "testers" },
  { name: "Daichi Suzuki", initials: "DS", title: "QA Lead, Digital Sales", roles: ["MetLife QA Lead"], accessGroup: "testers" },
  { name: "Mei Kobayashi", initials: "MK", title: "Campaign Manager", roles: ["Business UAT Approver"], accessGroup: "testers" },
  { name: "Ren Takahashi", initials: "RT", title: "Release Manager", roles: ["Release"], accessGroup: "release" },
  { name: "Sora Watanabe", initials: "SW", title: "Platform Operations Lead", roles: ["MetLife IT / Platform Owner"], accessGroup: "operations" },
  { name: "Hana Ogawa", initials: "HO", title: "Finance Business Partner", roles: ["Budget Owner"], accessGroup: "finance" },
  { name: "Emi Nakamura", initials: "EN", title: "Compliance Officer · Governance", roles: ["Compliance"], accessGroup: "compliance" },
  { name: "Ishaan Verma", initials: "IV", title: "AIAE Platform Administrator", roles: ["Viewer"], accessGroup: "viewers" },
  ...JAPAN_NAMES.slice(10).map((name, i) => ({
    name,
    initials: name.split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase(),
    title: i === 2 ? "Customer journey specialist" : "Digital Sales team",
    roles: ["Viewer"],
    accessGroup: "viewers",
  })),
];

const jpDirectoryUsers = JP_PEOPLE.map((person, i) => ({
  id: `dir-${String(i + 1).padStart(3, "0")}`,
  initials: person.initials,
  name: person.name,
  title: person.title,
}));

const jpWorkspacePeople = JP_PEOPLE.map((person, i) => ({
  id: `per-${String(i + 1).padStart(3, "0")}`,
  directoryId: `dir-${String(i + 1).padStart(3, "0")}`,
  initials: person.initials,
  name: person.name,
  title: person.title,
  roles: person.roles,
  accessGroup: person.accessGroup,
  ...(i === 0 ? { isCurrentUser: true } : {}),
}));

function summaryStatsFor(items, locale) {
  return [
    {
      label: "In progress",
      value: items.filter((s) => !["POC", "Live"].includes(s.stage)).length,
      foot: "Design, build and review",
    },
    {
      label: "With outcome data",
      value: items.filter((s) => Number.isFinite(s.handoffs) && s.trend?.length > 0).length,
      foot: "Sample data",
    },
    {
      label: "Waiting for you",
      value: items.reduce((n, s) => n + s.pendingApprovals, 0),
      foot: items.some((s) => s.pendingApprovals > 0) ? "Approvals pending" : "Nothing to approve",
    },
    {
      label: "Advisor handoffs",
      value: items.reduce((n, s) => n + s.handoffs, 0).toLocaleString(locale),
      foot: "Sample data",
    },
  ];
}

function makeJapanData() {
  const transformed = Object.fromEntries(
    Object.entries(india).map(([key, value]) => {
      if (typeof value === "function") {
        if (key === "summaryStats") {
          return [key, (items = registrySystems) => summaryStatsFor(items, "ja-JP")];
        }
        if (key === "workItemUrl") {
          return [
            key,
            (workItemKey, baseUrl = "https://dev.azure.com/metlife-japan/Lead%20Management") =>
              india.workItemUrl(workItemKey, baseUrl),
          ];
        }
        return [key, (...args) => japanize(value(...args))];
      }
      return [key, japanize(value)];
    }),
  );

  const glossarySections = transformed.glossarySections.map((section) => ({
    ...section,
    terms: section.terms.map(([term, description]) => [
      term,
      term === "Region / instance"
        ? "Japan or India. Each has its own separate copy of AIAE, so data, rules and approvals never cross."
        : description,
    ]),
  }));

  return {
    ...transformed,
    clarificationQuestions: [
  {
    "id": "jp-cq-01",
    "question": "Which digital channels do you use to acquire leads today?",
    "reason": "Identify the entry points used in your current process.",
    "answerHint": "For example: organic, paid, agent-led, direct online purchase, or existing-customer enquiries through an app or portal.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      "IN_Workflows_and_Segments_v3.xlsx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-02",
    "question": "How does your process differ for existing customers compared with new prospects?",
    "reason": "Confirm where existing customers follow a different route.",
    "answerHint": "Describe the stages that differ and the journeys you run, such as renewal, retention, cross-sell or reactivation.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Workflows_and_Segments_v3.xlsx",
      "IN_Discovery_Workshop_Notes_2026-09.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-03",
    "question": "Which contact channels are permitted, and what consent and contact limits apply?",
    "reason": "Confirm the rules for contacting leads and customers.",
    "answerHint": "List allowed channels, where consent is recorded, and any opt-out, do-not-call, contact-hour or frequency rules.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Consent_DND_Contact_Rules.pdf",
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-04",
    "question": "Which systems hold lead, customer, policy, servicing and interaction data, and are they connected?",
    "reason": "Identify where the business information is held and how it is shared.",
    "answerHint": "Name the systems and connections used today. Note any gaps in linking the lead source to a policy sold.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Discovery_Workshop_Notes_2026-09.docx",
      "IN_Lead_Intake_Fields.csv",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-05",
    "question": "Where is AI or automation used today, and which decisions need human approval?",
    "reason": "Separate current automation from the human controls your market requires.",
    "answerHint": "Describe current automation and required reviews for advice, acceptance, communications, scoring, routing or rule changes.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Discovery_Workshop_Notes_2026-09.docx",
      "IN_Consent_DND_Contact_Rules.pdf",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-06",
    "question": "Which lead-management measures do you track today, and how do you define them?",
    "reason": "Confirm the measures already used to assess the process.",
    "answerHint": "For example: response time, lead-to-policy conversion, cost per policy sold, re-engagement or customer satisfaction.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-07",
    "question": "How do you decide which leads are ready to be passed on to an advisor?",
    "reason": "Describe the information, checks or customer actions used to confirm readiness.",
    "answerHint": "Include the criteria used today and who confirms that a lead is ready.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Workflows_and_Segments_v3.xlsx",
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-08",
    "question": "How are leads assigned to advisors, and who owns the follow-up?",
    "reason": "Describe the allocation rules, response expectations and what happens when an advisor is unavailable.",
    "answerHint": "Include who receives the lead, who follows up and how reassignment is handled.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Workflows_and_Segments_v3.xlsx",
      "IN_Discovery_Workshop_Notes_2026-09.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-09",
    "question": "What happens when a lead does not respond or is not ready to proceed?",
    "reason": "Describe your follow-up process, when contact stops and when a lead may be contacted again.",
    "answerHint": "Include how you pause, close or restart follow-up in the current process.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Workflows_and_Segments_v3.xlsx",
      "IN_Consent_DND_Contact_Rules.pdf",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-10",
    "question": "How do you identify and handle duplicate lead records?",
    "reason": "Describe how repeat enquiries are matched and what happens when information differs between records.",
    "answerHint": "Include the identifiers used and who resolves uncertain or conflicting matches.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Lead_Intake_Fields.csv",
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-11",
    "question": "How are application and policy outcomes reported back to the lead-management process?",
    "reason": "Describe who updates the outcome, when it is recorded and how it is linked to the original lead.",
    "answerHint": "Include the systems or teams that provide updates and any gaps in the return process.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "PNBMetLife_Lead_Nurturing_BRD_v1.0.docx",
      "IN_Discovery_Workshop_Notes_2026-09.docx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  },
  {
    "id": "jp-cq-12",
    "question": "Which parts of the current process require manual work or cause delays?",
    "reason": "Identify repeated tasks, handoff gaps or exceptions that the application should help address.",
    "answerHint": "Describe where the delay occurs, who handles it and what would help.",
    "required": false,
    "answerMode": "free_text",
    "suggestedAnswers": [],
    "sourceReferences": [
      "IN_Discovery_Workshop_Notes_2026-09.docx",
      "IN_Workflows_and_Segments_v3.xlsx",
    ],
    "ifSkipped": "This detail remains unconfirmed and must be reviewed before it is relied on."
  }
],
    understanding: {
      ...transformed.understanding,
      topics: transformed.understanding.topics.map((topic) => {
        const statements = {
          goal: "Nurture opted-in newsletter and quote leads through approved email and pass engaged leads to advisors.",
          journeys: "Route leads by survey answers, age and life event. Survey reminder rules still require confirmation.",
          data: "Proposed match identifiers are QUOTE_NO / MAIL_ID; retain source, consent and engagement evidence.",
          channels: "Email through Adobe Campaign only; Japanese or English copy after compliance review.",
          consent: "Gate every email on OPT_IN. Proposed quiet hours are 21:00–08:00 JST, with at most three follow-ups.",
          handoff: "Proposed rule-based priority score of 80; require advisor acceptance before recording an application.",
          tests: "AIAE will propose test cases for the POC; existing test coverage needs confirmation.",
        };
        const source = "Japan POC requirements (mock)";
        return { ...topic, statement: statements[topic.id], sources: [source],
          evidence: [],
          ...(topic.conflict ? { conflict: { title: "Survey reminder rule needs confirmation", detail: "Confirm the reminder rule against the market inputs." } } : {}),
          ...(topic.pending ? { pending: topic.pending.map((item) => ({ ...item, sources: [source], text: item.id === "consent-window" ? "Quiet hours 21:00–08:00 JST are proposed, not approved." : item.text })) } : {}),
        };
      }),
    },
    workspace: {
      productName: "AIAE Lead Management",
      regionCode: "JP",
      regionName: "Japan",
      workspaceName: "Digital Sales",
      systemLabel: "All projects",
    },
    currentUser: {
      initials: "AT",
      name: "Aiko Tanaka",
      role: "Business Owner · Japan · Digital Sales",
      department: "Digital Sales Manager, Japan",
    },
    glossarySections,
    systemFilters: [
      { label: "All stages", options: ["All stages", "In progress", "POC", "Live"] },
      {
        label: "All journeys",
        options: ["All journeys", "Newsletter subscriber", "Consultation request", "J1 Intake", "J2 Nurture", "J3 Revival"],
      },
      { label: "All channels", options: ["All channels", "Email", "LINE", "SMS", "WhatsApp", "Web"] },
      { label: "All owners", options: ["All owners", "Digital Sales", "Advisory"] },
    ],
    directoryUsers: jpDirectoryUsers,
    workspacePeople: jpWorkspacePeople,
    repositoryConnection: {
      provider: "GitHub",
      organisation: "metlife-jp-aiae",
      area: "Digital Sales",
      connectionNote: "Demo connection",
      note: "AIAE works on its own pull-request branch and proposes every change for human review. It never changes the default branch directly.",
      repositories: [
        {
          id: "repo-001",
          slug: "aiae-japan-lead-management-system",
          systemName: "Japan Lead Management System",
        },
      ],
    },
    regionDetails: {
      instanceName: "Japan AIAE instance",
      lockNote: "Region is fixed. Workspace details can be edited.",
      region: "Japan",
      phase: "POC",
      phaseNote: "Proof of concept on sample data. No live customers.",
      department: "Digital Sales",
      timeZone: "JST",
      channels: ["Email"],
      summary: "Lead management systems for MetLife Japan. Proof of concept.",
    },
    dataResidency: {
      blurb: "Lead data, documents, decisions and approvals for Japan · Digital Sales stay in the Japan AIAE instance. Japan and India never share data, rules or approvers.",
      references: [
        { id: "ref-001", title: "Japan privacy rules (APPI)", note: "Reference — confirm with Compliance" },
        { id: "ref-002", title: "Japan rules for marketing email (opt-in)", note: "Reference — confirm with Compliance" },
      ],
    },
    keyDates: [
      { id: "date-001", label: "Japan POC build starts", value: "7 Dec 2026" },
      { id: "date-002", label: "Japan POC build and test", value: "7 Dec 2026 – 18 Dec 2026" },
      { id: "date-003", label: "Human review and UAT", value: "21 Dec 2026 – 25 Dec 2026" },
      { id: "date-004", label: "POC handover decision", value: "14 Jan 2027" },
    ],
    outOfScope: [
      "Changes to Japan’s existing lead management system",
      "Live customers or live connections",
      "LINE and SMS (future tier)",
      "Predictive scoring models (the priority score stays rule-based)",
    ],
    newSystemRepository: {
      ...transformed.newSystemRepository,
      organisation: "metlife-jp-aiae",
      project: "Lead Management",
      repositories: [
        "aiae-japan-lead-management-system",
        "aiae-japan-lead-management-shared",
        "aiae-reference-content",
      ],
      workingBranch: "aiae/aiae-japan-lead-management-system",
    },
    requirements: [
      { id: "req-01", code: "REQ-01", title: "Capture newsletter and quote sign-ups as one lead record", systemId: JP_ID },
      { id: "req-02", code: "REQ-02", title: "Gate every email on opt-in (OPT_IN)", systemId: JP_ID },
      { id: "req-03", code: "REQ-03", title: "Route leads by survey answers, age and life event", systemId: JP_ID },
      { id: "req-04", code: "REQ-04", title: "No sends 21:00–08:00 JST, at most three follow-ups", systemId: JP_ID },
      { id: "req-05", code: "REQ-05", title: "Hand off at rule-based priority score 80", systemId: JP_ID },
      { id: "req-06", code: "REQ-06", title: "Send Japanese or English copy after compliance review", systemId: JP_ID },
      { id: "req-07", code: "REQ-07", title: "Require advisor acceptance before recording an application", systemId: JP_ID },
      { id: "req-08", code: "REQ-08", title: "Retain source, consent and engagement evidence for review", systemId: JP_ID },
    ],
    requirementDetails: {
      ...transformed.requirementDetails,
      version: 1,
      status: "Draft",
      businessOwner: "Aiko Tanaka",
      scope: {
        body:
          "A lead management system for MetLife Japan that captures newsletter, quote, consultation and seminar sign-ups, emails only people who opted in, routes each lead into one of four journeys and hands engaged leads to advisors in Salesforce. It runs as a proof of concept on sample data and must match the deployed Japan POC for J-01–J-04.",
        facts: [
          { label: "Goal", value: "More completed consultations within the same budget" },
          { label: "Market", value: "Japan · proof of concept · times in JST" },
          { label: "Channel", value: "Email through Adobe Campaign. LINE and SMS later." },
          { label: "Handoff", value: "Salesforce advisor queue with an 8-field summary" },
        ],
        cites: ["BRD v1.2 · Goals", "Workshop notes · Sep 2026"],
      },
      brd: {
        objective:
          "Email only opted-in people and hand ready leads to advisors in Salesforce.",
        inScope: [
          "Newsletter, quote, consultation and seminar sign-ups",
          "OPT_IN gating and quiet hours (proposed)",
          "Four journeys with survey and age-based routing",
          "Rule-based priority score",
          "Salesforce advisor handoff with an 8-field summary",
        ],
        dependencies: [
          "Approved Context Package, Version 1",
          "Adobe Campaign email access",
          "Compliance confirmation of quiet hours",
        ],
        gate: "The Business Owner approves the exact requirements version before Data design opens.",
      },
      itemExtras: {
        "REQ-01": { priority: "Must", exclusions: "Merging separate people who happen to share an email." },
        "REQ-02": { priority: "Must", exclusions: "Sending email on the basis of a service interaction alone." },
        "REQ-03": { priority: "Must", exclusions: "Free-text product recommendation." },
        "REQ-04": { priority: "Must", exclusions: "LINE and SMS sends; they are a later tier." },
        "REQ-05": { priority: "Should", exclusions: "Predictive or machine-learned scoring." },
        "REQ-06": { priority: "Must", exclusions: "Sending to a queue without the 8-field summary." },
        "REQ-07": { priority: "Should", exclusions: "Contacting active leads more often than their journey allows." },
        "REQ-08": { priority: "Must", exclusions: "Reading advisor outcomes back from Salesforce in the POC." },
      },
      items: [
        {
          id: "REQ-01",
          title: "Capture and de-duplicate sign-ups",
          type: "Functional",
          priority: "Must",
          flowStage: "capture",
          dependencies: [],
          businessReason: "Creates one trusted lead record before routing, emailing or handoff.",
          statement:
            "Capture newsletter, quote, consultation and seminar sign-ups, and match the same person across the three tables by email.",
          acceptance:
            "A person who signs up twice is stored once, with both sources recorded.",
          exclusions: "Merging separate people who happen to share an email.",
          status: "drafted",
          cites: ["Schema · 3 lead tables", "BRD v1.2 · §2 Lead capture"],
          rewrite: {
            statement:
              "Capture every newsletter, quote, consultation and seminar sign-up. When the same email appears in more than one table, keep one lead and record each source.",
            acceptance:
              "A person who signs up twice is stored once, and both sign-ups are listed on the lead.",
          },
        },
        {
          id: "REQ-02",
          title: "Email only people who opted in",
          type: "Functional",
          priority: "Must",
          flowStage: "consent",
          dependencies: ["REQ-01"],
          businessReason: "Protects opt-in and prevents email to people who withdrew consent.",
          statement:
            "Send lead management email only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email.",
          acceptance:
            "No email is queued for a lead whose opt-in is 0, missing or withdrawn.",
          exclusions: "Sending email on the basis of a service interaction alone.",
          status: "drafted",
          cites: ["Consent rules · §1 Opt-in", "Schema · OPT_IN"],
          rewrite: {
            statement:
              "Send lead management email only to people whose OPT_IN is 1. If the opt-in is missing or has been withdrawn, send nothing.",
            acceptance:
              "A lead with OPT_IN 0, no OPT_IN or a withdrawn opt-in never has an email queued.",
          },
        },
        {
          id: "REQ-03",
          title: "Route each lead to the right journey",
          type: "Functional",
          priority: "Must",
          flowStage: "routing",
          dependencies: ["REQ-01"],
          businessReason: "Keeps each lead on one relevant journey instead of conflicting messages.",
          statement:
            "Route each lead using survey answers (consideration status ANS3, life event ANS4, asset formation ANS5) and age (from POWN_DOB) into four journeys: Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant.",
          acceptance:
            "Each sample lead lands in exactly one journey that matches its answers and age band.",
          exclusions: "Free-text product recommendation.",
          status: "drafted",
          cites: ["Journeys deck · Survey routing", "Schema · ANS3–ANS5"],
          rewrite: {
            statement:
              "Put each lead into one of four journeys (Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant) using the survey answers ANS3, ANS4 and ANS5 and the age band from POWN_DOB.",
            acceptance:
              "Every sample lead ends up in exactly one journey that fits its answers and age band.",
          },
        },
        {
          id: "REQ-04",
          title: "Respect quiet hours and follow-up limits",
          type: "Functional",
          priority: "Must",
          flowStage: "nurture",
          dependencies: ["REQ-02", "REQ-03"],
          businessReason: "Controls when and how often email is sent so the journey stays consistent.",
          statement:
            "No email 21:00–08:00 JST (proposed). At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.",
          acceptance:
            "Email due during quiet hours is held until 08:00 JST, and a 4th follow-up is never sent.",
          exclusions: "LINE and SMS sends; they are a later tier.",
          status: "drafted",
          cites: ["Consent rules · §3 Quiet hours", "Workshop notes · follow-ups"],
          rewrite: {
            statement:
              "Hold email between 21:00 and 08:00 JST (proposed). Send at most 3 follow-ups, starting 1 day after sign-up, and skip the survey reminder when the survey is already done.",
            acceptance:
              "An email due during quiet hours waits until 08:00 JST, and no lead ever gets a 4th follow-up.",
          },
        },
        {
          id: "REQ-05",
          title: "Rule-based priority score",
          type: "Functional",
          priority: "Should",
          flowStage: "priority",
          dependencies: ["REQ-03", "REQ-04"],
          businessReason: "Makes advisor handoff decisions explainable.",
          statement:
            "Score priority from email opens and clicks and consultation-page visits. Every score change is explainable.",
          acceptance: "Each score change lists the events that caused it.",
          exclusions: "Predictive or machine-learned scoring.",
          status: "drafted",
          cites: ["BRD v1.2 · §5 Priority score"],
          rewrite: {
            statement:
              "Raise a lead’s priority score (rule-based) when they open or click an email or visit the consultation page, and keep the reason for every change.",
            acceptance: "Every score change shows the events that caused it.",
          },
        },
        {
          id: "REQ-06",
          title: "Hand off ready leads to advisors",
          type: "Functional",
          priority: "Must",
          flowStage: "handoff",
          dependencies: ["REQ-05"],
          businessReason: "Gives advisors the context they need to take the next action.",
          statement:
            "Leads at priority 80+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.",
          acceptance:
            "Leads at 80+ reach the advisor queue within 5 minutes with all 8 fields.",
          exclusions: "Sending to a queue without the 8-field summary.",
          status: "drafted",
          cites: ["BRD v1.2 · §6 Advisor handoff", "Your answer · handoff fields"],
          rewrite: {
            statement:
              "Send a lead to the Salesforce advisor queue when its priority score reaches 80 or when it asks for a consultation, with the 8-field handoff summary.",
            acceptance:
              "A lead at 80+ is in the advisor queue within 5 minutes, with all 8 summary fields filled.",
          },
        },
        {
          id: "REQ-07",
          title: "Slow down dormant leads",
          type: "Functional",
          priority: "Should",
          flowStage: "nurture",
          dependencies: ["REQ-02", "REQ-03"],
          businessReason: "Prevents repeated email to leads who have stopped engaging.",
          statement:
            "Leads with no activity for 180 days move to a monthly revival email (reference rule).",
          acceptance: "An inactive lead gets at most one email a month.",
          exclusions: "Contacting active leads more often than their journey allows.",
          status: "drafted",
          cites: ["Journeys deck · Dormant leads"],
          rewrite: {
            statement:
              "When a lead has done nothing for 180 days, switch it to one revival email a month (reference rule).",
            acceptance: "A lead inactive for 180 days receives no more than one email a month.",
          },
        },
        {
          id: "REQ-08",
          title: "Record decisions and match the deployed Japan POC",
          type: "Functional",
          priority: "Must",
          flowStage: "audit",
          dependencies: ["REQ-02", "REQ-04", "REQ-06"],
          businessReason: "Makes every send, hold and handoff traceable for review.",
          statement:
            "Keep an audit trail of every send, hold and handoff decision with its rule and version. Outputs match the deployed Japan POC for J-01–J-04.",
          acceptance: "J-01–J-04 pass, and each decision shows its rule and version.",
          exclusions: "Reading advisor outcomes back from Salesforce in the POC.",
          status: "drafted",
          cites: ["UAT cases · J-01–J-04"],
          rewrite: {
            statement:
              "Log every send, hold and handoff with the rule and version that decided it, and produce the same results as the deployed Japan POC for J-01–J-04.",
            acceptance:
              "J-01 to J-04 pass, and every decision in the log names its rule and version.",
          },
        },
      ],
      nonFunctional: [
        { id: "NFR-01", title: "Times in Japan time", text: "Every schedule, hold and report uses JST." },
        { id: "NFR-02", title: "Data stays in Japan", text: "Lead data is stored and processed only in the Japan AIAE instance (confirm with Compliance)." },
        { id: "NFR-03", title: "Fast advisor handoff", text: "A ready lead reaches the advisor queue within 5 minutes." },
        { id: "NFR-04", title: "Sample data in the POC", text: "The proof of concept runs on sample leads and never contacts live customers." },
        { id: "NFR-05", title: "Explainable decisions", text: "Every send, hold and handoff can be traced to its rule and version." },
      ],
      measures: [
        { id: "SM-01", title: "Completed consultations", text: "More completed consultations within the same budget, against the KPI baseline from the deployed Japan POC." },
        { id: "SM-02", title: "Zero consent breaches", text: "No email to a lead without OPT_IN 1, and none during quiet hours." },
        { id: "SM-03", title: "Handoff time", text: "Leads at priority 80+ reach an advisor within 5 minutes." },
        { id: "SM-04", title: "Matches the deployed POC", text: "J-01–J-04 produce the same outcomes as the deployed Japan POC." },
      ],
      assumptions: [
        { id: "AS-01", title: "Quiet hours are proposed", text: "Quiet hours of 21:00–08:00 JST stay proposed until Compliance confirms them." },
        { id: "AS-02", title: "Four prospect types first", text: "Data is confirmed for 4 of 8 prospect types. The other four follow discovery." },
        { id: "AS-03", title: "Salesforce is one-way", text: "Salesforce is not connected back in the POC, so advisor outcomes are not read." },
        { id: "AS-04", title: "Page visits after linking", text: "Consultation-page visits count once Adobe Analytics is linked to lead IDs." },
      ],
      questions: [
        {
          id: "RQ-1",
          affects: "REQ-04",
          topic: "Follow-ups",
          text: "Does the survey reminder count toward the 3 follow-ups?",
          why: "REQ-04 allows at most 3 follow-ups, but the journeys deck lists the survey reminder separately.",
          impact: "Until this is recorded, AIAE cannot finalize or test the follow-up limit in REQ-04.",
          cites: ["Journeys deck · Survey reminder"],
          options: [
            {
              value: "separate",
              label: "No, it’s separate",
              effect: { field: "statement", append: "The survey reminder does not count toward the 3 follow-ups." },
            },
            {
              value: "counts",
              label: "Yes, it counts as one",
              effect: { field: "statement", append: "The survey reminder counts as one of the 3 follow-ups." },
            },
          ],
          defaultValue: "separate",
        },
        {
          id: "RQ-2",
          affects: "REQ-06",
          topic: "Handoff",
          text: "A consultation request can arrive without an email address (web-to-call). Should it still go to an advisor?",
          why: "T_CONSULT_REQ allows an empty EMAIL_ADDRESS. REQ-06 hands consultation requests to advisors, but REQ-01 matches people by email.",
          impact: "Until this is recorded, AIAE cannot finalize the handoff check in REQ-06.",
          cites: ["Schema · T_CONSULT_REQ"],
          options: [
            {
              value: "phone",
              label: "Yes, with the phone number",
              effect: { field: "acceptance", append: "A consultation request without an email still reaches the advisor queue, with the phone number." },
            },
            {
              value: "hold",
              label: "No, hold it",
              effect: { field: "acceptance", append: "A consultation request without an email is held until an email is added." },
            },
          ],
          defaultValue: "phone",
        },
      ],
      approvesUnlock: "Data design unlocks: AIAE maps your lead data sources to the new system.",
    },
    systemOverview: {
      ...transformed.systemOverview,
      blueprint: {
        rows: [
          { label: "Target Audiences", value: "Newsletter subscriber, Consultation request" },
          { label: "Delivery Channels", value: "Email · Adobe Campaign" },
          { label: "Primary Match Key", value: "QUOTE_NO / MAIL_ID", mono: true, suffix: "Canonical" },
          { label: "Contact Window", value: "09:00–21:00 JST", suffix: "No sends 21:00–08:00 JST" },
          { label: "Sales Handoff", value: "Salesforce · sales / consultation", suffix: "at priority score ≥ 80" },
          { label: "Supported Languages", value: "Japanese, English" },
        ],
        basedOn: { documents: 6, answers: 12 },
      },
      owners: [
        { label: "Business Owner", personId: "dir-001" },
        { label: "Data Owner", personId: "dir-002" },
      ],
      repositoryLabel: "aiae-japan-lead-mana…",
    },
    systemSettings: {
      ...transformed.systemSettings,
      general: {
        ...transformed.systemSettings.general,
        shortName: "Japan Lead Management System",
      },
      repository: {
        ...transformed.systemSettings.repository,
        provider: "GitHub",
        organisation: "metlife-jp-aiae",
        area: "Digital Sales",
        repository: "aiae-japan-lead-management-system",
        workingBranch: "aiae/aiae-japan-lead-management-system",
        connectedAt: "14 Oct 2026 · 16:03 JST",
      },
    },
    systemFiles: {
      ...transformed.systemFiles,
      questionsTotal: 12,
    },
    monitoringConnections: {
      ...transformed.monitoringConnections,
      environment: {
        ...transformed.monitoringConnections.environment,
        region: "Japan",
        resourceGroup: "lead-management-jp-poc",
        identity: "aiae-monitoring-reader-jp",
        url: "https://newsletter.metlife-japan.example",
        database: "lead-management-jp-poc / monitoring views",
        logs: "lead-management-jp-poc-logs / AppTraces",
        metrics: "lead-management-jp-poc-insights",
        langsmith: "lead-management-jp-poc-traces",
        alerts: "lead-management-jp-operations",
      },
    },
    monitoringOverview: {
      ...transformed.monitoringOverview,
      trafficNote: "POC: only leads with email opt-in (OPT_IN) are contacted.",
      healthBody: "No breach appears in the latest sample evidence; one advisor handoff suggestion needs review.",
      heroLabel: "leads handed to advisors",
      funnel: [
        { id: "captured", label: "Captured", count: 1240 },
        { id: "optedIn", label: "Opted in", count: 930 },
        { id: "nurture", label: "In lead management", count: 860 },
        { id: "priority", label: "Priority score 80+", count: 112 },
        { id: "handedOff", label: "Handed to advisors", count: 96 },
      ],
      funnelPrev: [1180, 880, 820, 96, 82],
      filters: {
        journeys: [
          { value: "newsletter", label: "Newsletter subscriber", share: 0.58, mult: [1, 1.02, 1, 1.18, 1.22] },
          { value: "consultation", label: "Consultation request", share: 0.42, mult: [1, 0.98, 1, 1.1, 1.12] },
        ],
        sources: [
          { value: "quote", label: "Newsletter / quote registration", share: 0.62, mult: [1, 1.04, 1, 1.06, 1.06] },
          { value: "consult", label: "Consultation request form", share: 0.38, mult: [1, 0.98, 1, 1.02, 1.04] },
        ],
        channels: [
          { value: "email", label: "Email · Adobe Campaign", share: 1, mult: [1, 1, 1, 1, 1] },
        ],
      },
      stuck: [
        { id: "optin", icon: "shield", count: 310, label: "{n} leads have no OPT_IN evidence", reason: "No email is sent until opt-in is recorded." },
        { id: "quiet", icon: "clock", count: 128, label: "{n} sends held by proposed quiet hours", reason: "No sends 21:00–08:00 JST." },
        { id: "handoff", icon: "handoff", count: 41, label: "{n} priority leads wait for advisor acceptance", reason: "REC-01 reviews the handoff queue." },
      ],
      dropText: "Biggest drop: 93 opted-in leads are still in nurture. REC-01 reviews advisor handoff readiness.",
    },
  };
}

const japanData = makeJapanData();
const datasets = { [JP_ID]: japanData, [IN_ID]: india };

let activeSystemId = JP_ID;

/** Keep the data façade aligned with the project in the current URL. */
export function syncSystemDataFromPath(pathname =
  typeof window === "undefined" ? "" : window.location.pathname) {
  const match = pathname.match(/^\/systems\/([^/]+)/);
  const candidate = match?.[1];
  activeSystemId =
    candidate && candidate !== "new" && registrySystems.some((s) => s.id === candidate)
      ? candidate
      : JP_ID;
  return activeSystemId;
}

// Modules that derive constants at import time need the right market before
// the first render, especially on a direct load of /systems/sys-001/....
syncSystemDataFromPath();

function currentData() {
  syncSystemDataFromPath();
  return datasets[activeSystemId] ?? japanData;
}

/** Monitoring cards on a portfolio page show each project's own sample funnel. */
export function monitoringOverviewFor(systemId) {
  return datasets[systemId]?.monitoringOverview ?? japanData.monitoringOverview;
}

const proxyCache = new Map();

/** A stable reference that resolves its contents from the active market. */
function live(name) {
  if (proxyCache.has(name)) return proxyCache.get(name);

  const target = india[name];
  const handler = {
    get(_target, prop) {
      const value = currentData()[name];
      const resolved = Reflect.get(value, prop, value);
      return typeof resolved === "function" && prop !== "constructor"
        ? resolved.bind(value)
        : resolved;
    },
    set(_target, prop, next) {
      return Reflect.set(currentData()[name], prop, next);
    },
  };
  if (typeof target === "function") {
    handler.apply = (_target, thisArg, args) =>
      Reflect.apply(currentData()[name], thisArg, args);
    handler.construct = (_target, args, newTarget) =>
      Reflect.construct(currentData()[name], args, newTarget);
  }

  const proxy = new Proxy(target, handler);
  proxyCache.set(name, proxy);
  return proxy;
}

/* Local exports below deliberately shadow the embedded India names. */
export const workspace = live("workspace");
export const systems = registrySystems;
export const summaryStats = live("summaryStats");
export const currentUser = live("currentUser");
export const gettingStarted = live("gettingStarted");
export const glossarySections = live("glossarySections");
export const keyboardShortcuts = live("keyboardShortcuts");
export const systemFilters = live("systemFilters");
export const directoryUsers = live("directoryUsers");
export const workspaceRoles = live("workspaceRoles");
export const accessGroups = live("accessGroups");
export const workspacePeople = live("workspacePeople");
export const approverDecisions = live("approverDecisions");
export const repositoryConnection = live("repositoryConnection");
export const regionDetails = live("regionDetails");
export const dataResidency = live("dataResidency");
export const keyDates = live("keyDates");
export const outOfScope = live("outOfScope");
export const documentGroups = live("documentGroups");
export const referenceDocuments = live("referenceDocuments");
export const referenceIntake = live("referenceIntake");
export const systemApproverRoles = live("systemApproverRoles");
export const systemReviewStages = live("systemReviewStages");
export const newSystemRepository = live("newSystemRepository");
export const requirements = live("requirements");
export const systemOverview = live("systemOverview");
export const systemSettings = live("systemSettings");
export const systemFiles = live("systemFiles");
export const systemChat = live("systemChat");
export const clarificationQuestions = live("clarificationQuestions");
export const understanding = live("understanding");
export const pendingPriorities = live("pendingPriorities");
export const pendingTreatments = live("pendingTreatments");
export const contextPackage = live("contextPackage");
export const contextGate = live("contextGate");
export const requirementGate = live("requirementGate");
export const requirementDetails = live("requirementDetails");
export const dataSources = live("dataSources");
export const mappingGate = live("mappingGate");
export const mappingRequirements = live("mappingRequirements");
export const fieldMapping = live("fieldMapping");
export const flowGate = live("flowGate");
export const dataFlow = live("dataFlow");
export const dataFlowGraph = live("dataFlowGraph");
export const modelGate = live("modelGate");
export const dataModel = live("dataModel");
export const architecture = live("architecture");
export const componentDetail = live("componentDetail");
export const prototypeScreens = live("prototypeScreens");
export const buildPlan = live("buildPlan");
export const testScenarios = live("testScenarios");
export const codingRun = live("codingRun");
export const codeReview = live("codeReview");
export const sandboxBuild = live("sandboxBuild");
export const syntheticData = live("syntheticData");
export const sampleDataRun = live("sampleDataRun");
export const testingRun = live("testingRun");
export const userTesting = live("userTesting");
export const candidateHandoff = live("candidateHandoff");
export const monitoringConnections = live("monitoringConnections");
export const monitoringOverview = live("monitoringOverview");
export const changeDefs = live("changeDefs");
export const manualChangeDef = live("manualChangeDef");
export const CHANGE_PROGRESS_WEIGHTS = live("CHANGE_PROGRESS_WEIGHTS");
export const monitoringHealth = live("monitoringHealth");
export const boardMembers = live("boardMembers");
export const boardLabels = live("boardLabels");
export const workItemTypes = live("workItemTypes");
export const workItemTypeTone = live("workItemTypeTone");
export const boardColumns = live("boardColumns");
export const boardProject = live("boardProject");
export const boardProjectFor = live("boardProjectFor");
export const aiWorkItemsByModuleId = live("aiWorkItemsByModuleId");
export const workItemUrl = live("workItemUrl");
export const boardSprints = live("boardSprints");
export const boardCapacity = live("boardCapacity");
export const boardBacklog = live("boardBacklog");
export const timeAndBudgetEstimate = live("timeAndBudgetEstimate");
export const aiTasksFor = live("aiTasksFor");
export const enablerNeeded = live("enablerNeeded");
export const enablerRecords = live("enablerRecords");
export const governancePack = live("governancePack");
export const enablerStage04Needs = live("enablerStage04Needs");
export const candidate = live("candidate");
export const buildCandidateWorkspace = live("buildCandidateWorkspace");
export const metlifeValidation = live("metlifeValidation");
export const pipelineTasks = live("pipelineTasks");
export const pipelineChecks = live("pipelineChecks");
export const demonstration = live("demonstration");
export const repositoryBaseline = live("repositoryBaseline");
export const scenarioCases = live("scenarioCases");
export const caseDependencies = live("caseDependencies");
export const qaGate = live("qaGate");
export const testCasesScreen = live("testCasesScreen");

/* Plain shared copy and constants. */
export const shortcutsNote = india.shortcutsNote;
export const documentRules = india.documentRules;
export const approverNote = india.approverNote;
export const stageApproverNote = india.stageApproverNote;
export const searchScopeNote = india.searchScopeNote;
export const CASES_PER_SCENARIO = india.CASES_PER_SCENARIO;

/** Document-style Understanding view; existing topic IDs remain stable for pending records. */
export function understandingDocumentFor(systemId) {
  const data = datasets[systemId] ?? currentData();
  const jp = data === japanData;
  const topics = data.understanding.topics;
  const byId = (id) => topics.find((topic) => topic.id === id);
  const docs = Object.values(data.referenceDocuments).flat().filter((doc) => doc.reference);
  const section = (id, title, body, topicIds = [], sourceIds = []) => ({
    id, title, body, topics: topicIds.map(byId).filter(Boolean),
    sources: docs.filter((doc) => sourceIds.includes(doc.id)).map((doc) => doc.name),
  });
  return {
    topics, questions: data.clarificationQuestions, documents: docs,
    sections: [
      section("overview", "What we are developing", jp ? registrySystems[0].summary : india.systems[0].summary),
      section("objectives", "Business objectives and success measures", jp ? "Move opted-in leads toward advisor consultation. Confirm measurement definitions, baselines and targets during review." : "Move qualified leads to sales faster. Candidate measures include survey completion, time to first sales contact and unsubscribe rate; baselines and targets require approval.", ["goal"], ["doc-001"]),
      section("people", "People and responsibilities", jp ? "Digital Sales owns the business outcome; the Data Owner reviews data use, and Compliance reviews messaging. Advisor allocation and follow-up ownership still need confirmation." : "The Business Owner reviews requirements, the Data Owner reviews data use, and Compliance reviews outreach changes. Salesforce handoff ownership and dormant-revival ownership require confirmation."),
      section("scope", "Release scope and boundaries", jp ? "POC on sample data only. Live connections, live customers, LINE, SMS and predictive scoring are out of scope." : "The India POC covers digital lead nurturing. Confirm the workflows with approved templates and the integration boundaries before release."),
      section("behaviour", "End-to-end application behaviour", jp ? "Capture newsletter and quote sign-ups, match lead records, check opt-in, route by survey answers and life event, send approved email, then hand qualified leads to an advisor." : "Capture digital leads, check duplicates and channel consent, route into approved workflows, follow up and hand qualified leads to sales.", ["journeys"]),
      section("data", "Data and integration contracts", jp ? "The proposed match identifiers are QUOTE_NO / MAIL_ID. Adobe Campaign supports email and Salesforce is the proposed handoff destination. Confirm integration contracts and refresh frequency." : "Confirm source systems, field mappings, access and refresh frequency before integration.", ["data"]),
      section("contact", "Contact timing and follow-up", "Contact rules and message templates must be confirmed before use.", ["channels", "consent"]),
      section("human", "Human review and AI boundaries", "AIAE prepares proposed work; named reviewers approve required gates. Confirm which business decisions require human review. No live customer processing is implied by this POC."),
      section("handoff", "Qualification, advisor handoff and policy outcomes", jp ? "Advisor acceptance is required before recording an application. Confirm allocation, follow-up and policy outcome reporting." : "Confirm queue ownership, advisor acceptance and how policy outcomes are linked to the originating lead.", ["handoff"]),
      section("acceptance", "Acceptance and evidence", "Validate the agreed requirements on sample data and retain evidence for human review.", ["tests"]),
      section("sources", "Source basis", "The following mock reference inputs form the starting basis. Source conflicts and unconfirmed rules remain visible; inclusion does not imply approval."),
      section("confirmation", "What still needs confirmation", "Review unresolved clarification responses and record owners and next actions for outstanding gaps and decisions."),
      section("documents", "Documents used", "Reference inputs listed for this market in the mock dataset."),
    ],
  };
}

/** Presentation model for the Context Package; legacy package fixtures stay intact. */
export function contextPackageDocumentFor(systemId) {
  const data = datasets[systemId] ?? currentData();
  const pkg = data.contextPackage;
  const doc = understandingDocumentFor(systemId);
  const get = (id) => pkg.sections.find((section) => section.id === id);
  const pick = (...ids) => doc.sections.filter((section) => ids.includes(section.id));
  return { ...pkg, sections: [
    { ...get("scope"), title: "Business summary", blurb: "", blocks: pick("overview", "objectives", "people", "scope") },
    { ...get("sources"), title: "Documents used", blurb: "Each input, its owner, version and permitted use." },
    { ...get("journeys"), title: "How a lead moves through the system", blurb: "", blocks: pick("behaviour") },
    { id: "open", title: "What still needs confirmation", blurb: "Unresolved questions and decisions remain open after approval." },
    { id: "operation", title: "How the system will work", blurb: "", blocks: pick("people", "handoff", "contact", "human", "data", "acceptance"), assumptions: get("assumptions")?.assumptions ?? [] },
  ], legacy: pkg };
}
