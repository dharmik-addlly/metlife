export const lifecycleModules = [
  {
    id: "context",
    label: "Context",
    views: [
      { id: "inputs", label: "Inputs" },
      { id: "clarification", label: "Clarification questions" },
      { id: "understanding", label: "Context package" },
      { id: "package", label: "Context package" },
    ],
  },
  {
    id: "requirements",
    label: "Requirements",
    /** What has to be approved before this module opens. */
    gate: "Context package",
    views: [{ id: "review", label: "Review & approve" }],
  },
  {
    id: "data",
    label: "Data Design",
    /** What has to be approved before this module opens. */
    gate: "Requirements",
    views: [
      { id: "sources", label: "Sources" },
      { id: "mapping", label: "Field mapping" },
      { id: "flow", label: "Data flow" },
      { id: "model", label: "ER Diagram & approval" },
    ],
  },
  {
    id: "design",
    label: "Solution Design",
    /** What has to be approved before this module opens. */
    gate: "Data Design",
    views: [
      { id: "architecture", label: "Architecture & approval" },
    ],
  },
  {
    id: "cases",
    label: "Test Cases",
    gate: "Solution Design",
    views: [{ id: "cases", label: "Generate, review & approve" }],
  },
  {
    id: "interactive-prototype",
    label: "Interactive Prototype",
    gate: "Test Cases",
    views: [{ id: "prototype", label: "Prototype & approval" }],
  },
  {
    id: "synthetic-data",
    label: "Synthetic Test Data",
    gate: "Interactive Prototype",
    views: [{ id: "data", label: "Dataset" }],
  },
  {
    id: "plan",
    label: "Implementation Plan",
    /** What has to be approved before this module opens. */
    gate: "Synthetic Test Data",
    views: [
      { id: "plan", label: "Plan" },
    ],
  },
  {
    id: "build",
    label: "Build",
    gate: "Implementation Plan",
    views: [{ id: "tasks", label: "Tasks" }],
  },
  {
    id: "test",
    label: "Application Testing & Handover",
    gate: "Build",
    views: [
      { id: "final", label: "Application testing" },
      { id: "handover", label: "Handover" },
    ],
  },
];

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
