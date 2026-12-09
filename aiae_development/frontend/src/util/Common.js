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
      { id: "inputs", label: "Inputs" },
      { id: "clarification", label: "Clarification questions" },
      { id: "understanding", label: "Context package" },
      { id: "package", label: "Context package", tabParent: "understanding" },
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
    label: "Data Design",
    /** What has to be approved before this module opens. */
    gate: "Requirements",
    description: null,
    views: [
      { id: "sources", label: "Sources" },
      { id: "mapping", label: "Field mapping" },
      { id: "flow", label: "Data flow" },
      { id: "model", label: "ER Diagram & approval" },
    ],
  },
  {
    id: "design",
    stageId: "08",
    gateQuestion: "Architecture and design accepted?",
    label: "Solution Design",
    /** What has to be approved before this module opens. */
    gate: "Data Design",
    description: null,
    views: [
      { id: "architecture", label: "Architecture & approval" },
    ],
  },
  {
    id: "cases",
    stageId: "05",
    gateQuestion: "Test cases and expected results approved?",
    label: "Test Cases",
    gate: "Solution Design",
    description: null,
    views: [{ id: "cases", label: "Generate, review & approve" }],
  },
  {
    id: "interactive-prototype",
    stageId: "06",
    gateQuestion: "Interactive prototype reviewed and approved?",
    label: "Interactive Prototype",
    gate: "Test Cases",
    description: null,
    views: [{ id: "prototype", label: "Prototype & approval" }],
  },
  {
    id: "synthetic-data",
    stageId: "07",
    gateQuestion: "Synthetic test dataset reviewed and approved?",
    label: "Synthetic Test Data",
    gate: "Interactive Prototype",
    description: null,
    views: [{ id: "data", label: "Dataset" }],
  },
  {
    id: "plan",
    stageId: "08",
    gateQuestion: "Implementation plan and estimates approved?",
    label: "Implementation Plan",
    /** What has to be approved before this module opens. */
    gate: "Synthetic Test Data",
    description: null,
    views: [
      { id: "plan", label: "Plan" },
    ],
  },
  {
    id: "build",
    stageId: "09",
    gateQuestion: "Have all implementation task checks passed?",
    label: "Build",
    gate: "Implementation Plan",
    description: null,
    views: [{ id: "tasks", label: "Tasks" }],
  },
  {
    id: "test",
    stageId: "10",
    gateQuestion: "Final checks passed, evidence and handover approved?",
    label: "Application Testing & Handover",
    gate: "Build",
    description: null,
    views: [
      { id: "final", label: "Application testing" },
      { id: "handover", label: "Handover" },
    ],
  },
];

/* The legacy demonstration is deliberately unregistered. */

export const countedLifecycleModules = lifecycleModules;

const step = (path, label) => ({ path, label });

// Presentation only. The execution graph and existing version URLs keep their stage IDs.
export const lifecycleSections = [
  { id: "requirements", label: "Requirements", steps: [
    step("context/inputs", "Inputs"),
    step("context/clarification", "Clarification questions"),
    step("context/package", "Context review"),
    step("requirements/review", "Business requirements"),
  ] },
  { id: "design", label: "Design", steps: [
    step("data/sources", "Data sources"), step("data/mapping", "Field mapping"),
    step("data/flow", "Data flow"), step("data/model", "ER diagram"),
    step("design/architecture", "Architecture"),
  ] },
  { id: "testing", label: "Validation", steps: [
    step("cases/cases", "Test cases"), step("interactive-prototype/prototype", "Interactive prototype"),
    step("synthetic-data/data", "Synthetic test data"),
  ] },
  { id: "build", label: "Build", steps: [
    step("plan/plan", "Implementation plan"), step("build/tasks", "Code build"),
  ] },
  { id: "handover", label: "Handover", steps: [
    step("test/final", "Application testing"), step("test/handover", "Handover"),
  ] },
];

export const sectionForModule = (moduleId) => lifecycleSections.find(({ steps }) =>
  steps.some(({ path }) => path.split("/")[0] === moduleId));
