export const backendStages = [
  "intake", "context", "requirements", "data_design", "solution_design",
  "test_cases", "interactive_prototype", "synthetic_data", "planning",
  "build", "test", "uat", "release", "live", "monitoring",
];

const review = (title, kind, stage, action, start, next, extra = {}) =>
  ({ title, kind, stage, action, start, next, ...extra });

export const lifecycleViews = {
  "context/understanding": review("Saved Understanding", "understanding", "context", null, null, null, { description: "Read the archived Understanding document." }),
  "context/package": review("Context package", "context_package", "context", "context_package", null, "requirements/review", {
    description: "Review the scope, business rules and open decisions. The approved package is used to draft Requirements.",
    idKey: "package_artifact_id",
  }),
  "requirements/review": review("Requirements", "requirement_baseline", "requirements", "requirements", "start_requirements", "data/sources", { description: "Define what to build, with clear descriptions and acceptance criteria." }),
  "data/sources": review("Source systems", "data_source_catalog", "data_design", null, "start_data_design", "data/mapping", { description: "Choose the files AIAE will use for field mapping." }),
  "data/mapping": review("Field mapping", "data_mapping_feasibility", "data_design", "data_design", null, "data/flow", { step: "mapping", description: "Review which fields are used, where they go, and what changes along the way." }),
  "data/flow": review("Data flow", "data_flow_design", "data_design", "data_design", null, "data/model", { step: "flow", description: "Follow the arrows from start to outcome." }),
  "data/model": review("ER diagram", "entity_relationship_design", "data_design", "data_design", null, "design/architecture", { step: "model", description: "Review the entities, fields and relationships in the application data model." }),
  "design/architecture": review("Solution design", "architecture_design", "solution_design", "architecture", "start_architecture", "cases/cases", { description: "Review the infrastructure, runtime AI, and open design decisions." }),
  "cases/cases": review("Test cases", "test_case_baseline", "test_cases", "test_cases", "start_test_cases", "interactive-prototype/prototype", { description: "Review what the application must demonstrate before handover." }),
  "interactive-prototype/prototype": review("Interactive prototype", "html_prototype", "interactive_prototype", "prototype", "start_prototype", "synthetic-data/data", { description: "Explore the application screens and check how each workflow behaves." }),
  "synthetic-data/data": review("Synthetic test data", "synthetic_dataset", "synthetic_data", "synthetic_data", "start_synthetic_data", "plan/plan", { description: "Check that the sample records cover the scenarios you need to test." }),
  "plan/plan": review("Implementation plan", "implementation_plan", "planning", "planning", "start_planning", "build/tasks", { description: "Review the work and dependencies needed to deliver your application." }),
  "build/tasks": review("Build", "build_candidate", "build", "build", "start_build", "test/final", { description: "Track implementation tasks and the checks on the generated application." }),
  "test/final": review("Application testing", "final_test_report", "test", "final_tests", "start_final_tests", "test/handover", { description: "Review the results of the final regression on the approved build." }),
  "test/evidence": review("Test evidence", "final_test_report", "test", null, null, "test/handover", { description: "Review the recorded test evidence for the approved build." }),
  "test/handover": review("Handover", "final_test_report", "test", null, null, null, { description: "Download the tested application and the materials for business acceptance." }),
};

export const moduleBackendStages = {
  context: "context",
  requirements: "requirements",
  data: "data_design",
  design: "solution_design",
  cases: "test_cases",
  "interactive-prototype": "interactive_prototype",
  "synthetic-data": "synthetic_data",
  plan: "planning",
  build: "build",
  test: "test",
};

export const isActiveRun = (run) => run.status === "queued" || run.status === "running";

const dataDesignActions = new Set(["start_data_design", "decide_data_design", "revise_data_design"]);
const dataDesignProgressSteps = {
  data_mapping: "mapping",
  data_flow: "flow",
  data_model: "model",
};

export function dataDesignRunStep(run) {
  if (!dataDesignActions.has(run?.action)) return null;
  const requested = run.action === "start_data_design" ? "mapping" : run.data_design_step;
  return dataDesignProgressSteps[run.current_stage] ?? dataDesignProgressSteps[`data_${requested}`] ?? null;
}

export function dataDesignStepActivity(activity, step) {
  return activity.filter((entry) => dataDesignProgressSteps[entry.stage] === step);
}

export function describeRun(run) {
  if (!run) return "";
  if (run.message === "Model request started" || run.message === "Model request measured") {
    return "AIAE is preparing the next deliverable.";
  }
  const codingStep = /^Observed coding tool step (\d+)$/.exec(run.message ?? "");
  if (codingStep) return `Updating application files · Step ${codingStep[1]}`;
  if (run.message?.startsWith("Repairing application:")) return "Updating application files.";
  return run.message ?? "Work is queued.";
}

export const isApproved = (artifact) =>
  Boolean(artifact?.approvals.length) && artifact.approvals.every((approval) => approval.status === "approved");


export function nextConversationStep(state, moduleId) {
  if (!state) return null;
  const { artifacts, clarification } = state;
  if (moduleId === "data" && state.current_stage === "data_design") {
    const step = dataDesignRunStep(state.runs.find((run) => isActiveRun(run) && dataDesignRunStep(run)));
    if (step) {
      const path = `data/${step}`;
      return { path, label: `View ${lifecycleViews[path].title.toLowerCase()} progress` };
    }
    if (!artifacts.data_mapping_feasibility) return { path: "data/sources", label: "Choose source files" };
  }
  const working = state.runs.some(isActiveRun);
  if (moduleId === "context" && artifacts.context_package) {
    return { path: "context/package", label: isApproved(artifacts.context_package) ? "View Context package" : "Review Context package" };
  }
  if (moduleId === "context") {
    return {
      path: "context/clarification",
      label: clarification ? "Answer clarification questions" : working ? "View Context progress" : "Open Context",
      remaining: clarification ? clarification.required - clarification.answered : 0,
    };
  }
  if (moduleId === "test" && isApproved(artifacts.final_test_report)) {
    return { path: "test/handover", label: "Open handover" };
  }
  const steps = Object.entries(lifecycleViews).filter(([path]) => path.startsWith(`${moduleId}/`));
  const current = steps.find(([, view]) => view.action
    ? !isApproved(artifacts[view.kind])
    : !artifacts[view.kind]) ?? steps.at(-1);
  if (!current) return null;
  const [path, view] = current;
  const title = view.title.toLowerCase();
  return {
    path,
    label: artifacts[view.kind] ? `Review ${title}` : working ? `View ${title} progress` : `Check ${title} status`,
  };
}
