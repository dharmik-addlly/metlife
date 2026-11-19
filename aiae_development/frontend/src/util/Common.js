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
    stageId: "02",
    gateQuestion: "BRD and requirement baseline approved?",
    label: "Requirements",
    /** What has to be approved before this module opens. */
    gate: "Context package",
    description: null,
    views: [{ id: "review", label: "Review & approve" }],
  },
  {
    id: "data",
    stageId: "03 · 04 · 05 · 06",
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
    id: "design",
    stageId: "08",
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
    stageId: "07",
    gateQuestion: "Build plan and estimate approved?",
    label: "Plan",
    /** What has to be approved before this module opens. */
    gate: "Design",
    description: null,
    views: [
      { id: "plan", label: "Build plan" },
      { id: "tests", label: "Test scenarios" },
    ],
  },
  {
    id: "build",
    stageId: "09 · 10",
    gateQuestion: "Candidate built, checked and G9-approved for testing?",
    label: "Build",
    /** What has to be approved before this module opens. */
    gate: "Plan",
    description: null,
    views: [
      { id: "candidate", label: "Build Candidate" },
      { id: "review", label: "What Changed" },
      { id: "pipeline", label: "Task Pipeline" },
      { id: "sandbox", label: "Dev Environment" },
    ],
  },
  {
    id: "test",
    stageId: "11",
    gateQuestion: "Test evidence recorded for MetLife handover?",
    label: "Test",
    /** What has to be approved before this module opens. */
    gate: "Build",
    description: null,
    views: [
      { id: "running", label: "Task tests" },
      { id: "final", label: "Final system testing" },
      { id: "evidence", label: "Evidence report" },
    ],
  },
];

/* `Demonstration.jsx` and `Handover.jsx` are retained but deliberately not
   registered: handover now appears at the end of the final evidence report. */

export const countedLifecycleModules = lifecycleModules;