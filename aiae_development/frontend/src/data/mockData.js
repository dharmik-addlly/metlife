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
    ["Open your assigned region", "Fixed by this deployment and your Entra ID group."],
    ["Create your first lead nurturing system", "Pick a type, add what you have and connect the repository."],
    ["Check what AIAE understood from your documents", "Source-linked facts, conflicts and what is still missing."],
    ["Answer AIAE's questions", "One question at a time; skip anything you are unsure about."],
    ["Get your first approval", "A named person approves required gates in the decision bar."],
  ],
};

/** "Glossary", grouped exactly as the prototype groups it. */
export const glossarySections = [
  {
    title: "Basics",
    terms: [
      ["AIAE", "AI-first Adaptive Engineering. MetLife\u2019s workspace for creating, changing and monitoring lead nurturing systems. AI agents do the groundwork; named people approve key delivery gates."],
      ["Lead nurturing system", "An application that captures interested customers, checks they agreed to be contacted, follows up with helpful messages and passes ready ones to an advisor."],
      ["Lead", "A person who has shown interest, for example by signing up for a newsletter or asking for a consultation."],
      ["Workspace", "A department\u2019s area that groups its systems, documents and people within one region."],
      ["Region / instance", "Japan or India. Each has its own separate copy of AIAE, so data, rules and approvals never cross."],
      ["POC / Pilot", "POC: a proof that it works (Japan, no live customers). Pilot: a first real trial (India, after approval)."],
      ["SSO", "Signing in with your MetLife company account."],
      ["Sample data", "Made-up records used for building, testing and this demo. Nothing connects to MetLife systems or customers."],
      ["Version", "A numbered state of your system, such as Version 1. Approvals always apply to one version."],
    ],
  },
  {
    title: "Lead nurturing",
    terms: [
      ["Consent", "The customer\u2019s permission to be contacted on a specific channel, such as email or SMS."],
      ["Opt-out / do-not-contact", "The customer has said stop, or is on a list of people who must not be contacted."],
      ["Contact window (quiet hours)", "The hours when contacting customers is allowed."],
      ["Journey", "The path a type of lead follows, for example young professional, life event or dormant revival."],
      ["Segment", "A group of leads that get the same messages and follow-ups."],
      ["Priority score (rule-based)", "A number showing how ready a lead is to talk to an advisor, worked out from agreed rules. Above the agreed threshold, the lead is handed off."],
      ["Handoff", "Passing a ready lead, with their history, to sales or an advisor."],
      ["Dormant revival", "Trying again with leads who have gone quiet for a long time."],
      ["Web-to-call", "A lead who asks online to be called back."],
      ["Baseline", "The results before a change, used for comparison."],
    ],
  },
  {
    title: "Building a system",
    terms: [
      ["Context package", "The approved documents and data that describe what to build."],
      ["System memory", "What AIAE remembers about your system: conversations, approved requirements and progress so far."],
      ["Requirement", "A rule the system must follow, written so someone can check it works."],
      ["Data source", "A system or file that holds lead information, for example a web form, Adobe Campaign or Salesforce."],
      ["Data mapping", "Which field in each source feeds which field in the new system, and how it is converted."],
      ["Prototype", "Clickable sample screens to try before anything is built."],
      ["Architecture", "A diagram of the system\u2019s parts and how they talk to each other."],
      ["Build plan", "The ordered list of work, risks and tests, approved before any code is written."],
      ["Test scenario", "A situation to try, with the result we expect."],
      ["Test sandbox", "A safe, separate copy where the system is built and tested with sample data."],
      ["User testing (UAT)", "Business users try the tested version and confirm it works as agreed."],
      ["Evidence report", "Saved test results linked to the exact version tested."],
      ["Feature branch", "A separate copy of the code where AIAE makes changes before they are reviewed and merged."],
      ["Code review", "A named reviewer checks and approves code changes before they join the main version."],
      ["Release record", "The record linking a release to its code, tests and approvals."],
    ],
  },
  {
    title: "Decisions",
    terms: [
      ["Approval", "A step where a named person must approve before work continues. AI agents never approve their own work."],
      ["Request changes", "The approver asks AIAE to revise something. AIAE prepares a revised draft to check."],
      ["Needs redo", "An earlier step changed, so a later approval no longer applies and must be checked again."],
      ["Guardrail", "An automatic safety check that every agent must pass."],
    ],
  },
  {
    title: "Monitoring and change",
    terms: [
      ["Monitoring", "Checking how the system runs and how leads move once it is in use."],
      ["Suggestion", "An improvement AIAE proposes from monitoring, with its evidence. Nothing changes until the Business Owner approves."],
      ["Improvement backlog", "Suggestions from monitoring waiting for the Business Owner\u2019s decision."],
      ["Inconclusive", "There is not enough evidence to say whether a change helped."],
      ["Change", "A controlled update to a system in use. The current version keeps running while AIAE builds and tests the next one."],
    ],
  },
  {
    title: "AI",
    terms: [
      ["Agent", "An AI helper that does one job, such as asking discovery questions or writing tests."],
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
  { label: "Demo tour: show or hide the panel", keys: ["Alt", "+", "Shift", "+", "T"] },
  { label: "Demo tour: next step", keys: ["Page Down", "or", "\u2192"] },
  { label: "Demo tour: previous step", keys: ["Page Up", "or", "\u2190"] },
  { label: "Demo tour: back to the first step", keys: ["Home"] },
  { label: "Demo tour: reset the demo data", keys: ["Alt", "+", "Shift", "+", "R"] },
];

export const shortcutsNote =
  "Demo tour keys work while the tour panel is open and you are not typing in a field.";

/** Filter options for the registry toolbar. */
export const systemFilters = [
  { label: "All stages", options: ["All stages", "In progress", "Pilot", "Live"] },
  {
    label: "All journeys",
    options: ["All journeys", "J1 Intake", "J2 Nurture", "J3 Revival", "J4 Escalation"],
  },
  { label: "All channels", options: ["All channels", "Email", "WhatsApp", "Web"] },
  { label: "All owners", options: ["All owners", "Advisory", "Distribution", "Marketing"] },
];