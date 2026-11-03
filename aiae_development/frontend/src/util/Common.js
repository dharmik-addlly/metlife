export const lifecycleModules = [
  {
    id: "context",
    stageId: "01",
    gateQuestion: "Understanding and scope basis accepted for BRD generation?",
    label: "Context",
    /** Every module is listed from day one; which are open is decided by the
        progress each one has actually made, not by this flag. */
    description: "Confirm the starting details for your system.",
    views: [
      { id: "clarification", label: "Clarification questions" },
      { id: "understanding", label: "Understanding" },
      { id: "package", label: "Context package" },
    ],
  },
  {
    id: "requirements",
    stageId: "01c · 02 · 02a",
    gateQuestion: "BRD, requirement baseline and POC test specification approved?",
    label: "Requirements",
    /** What has to be approved before this module opens. */
    gate: "Context package",
    description: null,
    views: [{ id: "review", label: "Review & approve" }, {id: "cases", label: "Test Cases"}],
  },
  {
    id: "data",
    stageId: "03",
    gateQuestion: "Synthetic representation accepted?",
    label: "Data",
    /** What has to be approved before this module opens. */
    gate: "Requirements",
    description: null,
    views: [
      { id: "sources", label: "Sources" },
      { id: "mapping", label: "Field mapping" },
      { id: "flow", label: "Data flow" },
      { id: "model", label: "ER Diagram" },
      { id: "synthetic", label: "Synthetic data" },
    ],
  },
  {
    id: "design",
    stageId: "04",
    gateQuestion: "Architecture and design accepted?",
    label: "Design",
    /** What has to be approved before this module opens. */
    gate: "Data",
    description: null,
    views: [
      { id: "architecture", label: "Architecture" },
      { id: "prototype", label: "Prototype & versions" },
    ],
  },
  {
    id: "plan",
    stageId: "05",
    gateQuestion: "Build plan and estimate approved?",
    label: "Plan",
    /** What has to be approved before this module opens. */
    gate: "Design",
    description: null,
    views: [
      { id: "plan", label: "Build plan" },
      { id: "budget", label: "Time & Budget"},
      { id: "tests", label: "Test scenarios" },
    ],
  },
  {
    id: "build",
    stageId: "06",
    gateQuestion: "Candidate built, checked and merged into development?",
    label: "Build",
    /** What has to be approved before this module opens. */
    gate: "Plan",
    description: null,
    views: [
      { id: "coding", label: "Coding" },
      { id: "review", label: "What Changed" },
      { id: "pipeline", label: "Task Pipeline" },
      { id: "sandbox", label: "Dev Environment" },
      { id: "test-data", label: "Load synthetic data" },
    ],
  },
  {
    id: "test",
    stageId: "07 · 08",
    gateQuestion: "Candidate ready to package for MetLife-led validation?",
    label: "Test",
    /** What has to be approved before this module opens. */
    gate: "Build",
    description: null,
    views: [
      { id: "running", label: "Testing" },
      { id: "evidence", label: "Test report" },
      { id: "demo", label: "Demonstration" },
    ],
  },
  {
    id: "handover",
    stageId: "09",
    gateQuestion: "Ready for MetLife validation, return for correction, or close?",
    label: "Handoff",
    /** What has to be approved before this module opens. */
    gate: "Demonstration",
    description: null,
    views: [{ id: "readiness", label: "Candidate handoff" }],
  },
  {
    id: "metlife",
    stageId: "M1–M5",
    label: "MetLife validation",
    note: "MetLife-led",
    /** MetLife's own work after handoff. AIAE records it and approves none of it. */
    gate: "Candidate handoff",
    description:
      "MetLife-owned. AIAE records what MetLife reports and never approves it.",
    views: [
      { id: "registration", label: "Registration & approvals" },
      { id: "onboard", label: "Onboard & provision" },
      { id: "pr", label: "PR & security" },
      { id: "sitqa", label: "SIT & QA" },
      { id: "uat", label: "UAT & acceptance" },
    ],
  },
  {
    id: "corrections",
    label: "Corrections",
    note: "On demand",
    /** Reached only from an applicable POC correction recorded by MetLife. */
    gate: "SIT and QA",
    description:
      "A small, fast correction on the unmerged candidate. AIAE fixes it on a feature branch and updates the pull request.",
    views: [
      { id: "scope", label: "Correction scope" },
      { id: "fix", label: "Fix on feature branch" },
      { id: "recheck", label: "Development re-check" },
      { id: "candidate", label: "Updated candidate & PR" },
      { id: "retest", label: "MetLife retest" },
    ],
  },
];

export const countedLifecycleModules = lifecycleModules.filter(
  (module) => !["metlife", "corrections"].includes(module.id),
);