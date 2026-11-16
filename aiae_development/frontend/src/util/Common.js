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
    stageId: "01c · 02",
    gateQuestion: "BRD and requirement baseline approved?",
    label: "Requirements",
    /** What has to be approved before this module opens. */
    gate: "Context package",
    description: null,
    views: [{ id: "review", label: "Review & approve" }],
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
      { id: "sources", label: "Source systems" },
      { id: "mapping", label: "Field mapping" },
      { id: "flow", label: "Data flow" },
      { id: "model", label: "ER Diagram" },
      { id: "cases", label: "Test Cases" },
      { id: "synthetic", label: "Synthetic data" },
    ],
  },
  {
    id: "plan",
    stageId: "04",
    gateQuestion: "Build plan and estimate approved?",
    label: "Plan",
    /** What has to be approved before this module opens. */
    gate: "Data",
    description: null,
    views: [
      { id: "plan", label: "Build plan" },
      { id: "enablers", label: "Enabler readiness" },
      { id: "budget", label: "Time & Budget"},
      { id: "tests", label: "Test scenarios" },
    ],
  },
  {
    id: "design",
    stageId: "05",
    gateQuestion: "Architecture and design accepted?",
    label: "Design",
    /** What has to be approved before this module opens. */
    gate: "Plan",
    description: null,
    views: [
      { id: "architecture", label: "Architecture" },
      { id: "prototype", label: "Prototype & versions" },
    ],
  },
  {
    id: "build",
    stageId: "06",
    gateQuestion: "Candidate built, checked and merged into development?",
    label: "Build",
    /** What has to be approved before this module opens. */
    gate: "Design",
    description: null,
    views: [
      { id: "coding", label: "Coding" },
      { id: "review", label: "What Changed" },
      { id: "pipeline", label: "Task Pipeline" },
      { id: "sandbox", label: "Dev Environment" },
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
];

export const countedLifecycleModules = lifecycleModules;