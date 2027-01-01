import { lifecycleModules, lifecycleSections } from "../navigation.js";
import { buildPageHref } from "../Build/buildPresentation.js";

export const backendStages = [
  "intake", "context", "requirements", "data_design", "solution_design",
  "test_cases", "interactive_prototype", "synthetic_data", "planning",
  "build", "test", "uat", "release", "live", "monitoring",
];

const review = (title, kind, stage, action, start, next, extra = {}) =>
  ({ title, kind, stage, action, start, next, ...extra });

export const lifecycleViews = {
  "context/understanding": review("Saved Understanding", "understanding", "context", null, null, null, { description: "Read the archived Understanding document." }),
  "context/package": review("Context review", "context_package", "context", "context_package", null, "requirements/review", {
    description: "Review the scope, business rules and open decisions. The approved package is used to draft Requirements.",
    idKey: "package_artifact_id",
  }),
  "requirements/review": review("Business requirements", "requirement_baseline", "requirements", "requirements", "start_requirements", "data/sources", { description: "Define what to build, with clear descriptions and acceptance criteria." }),
  "data/sources": review("Data sources", "data_source_catalog", "data_design", null, "start_data_design", "data/mapping", { description: "Choose the files AIAE will use for field mapping." }),
  "data/mapping": review("Field mapping", "data_mapping_feasibility", "data_design", "data_design", null, "data/flow", { step: "mapping", description: "Review which fields are used, where they go, and what changes along the way." }),
  "data/flow": review("Data flow", "data_flow_design", "data_design", "data_design", null, "data/model", { step: "flow", description: "Follow the arrows from start to outcome." }),
  "data/model": review("ER diagram", "entity_relationship_design", "data_design", "data_design", null, "design/architecture", { step: "model", description: "Review the entities, fields and relationships in the application data model." }),
  "design/architecture": review("Architecture", "architecture_design", "solution_design", "architecture", "start_architecture", "cases/cases", { description: "Review the infrastructure and how the application uses AI." }),
  "cases/cases": review("Test cases", "test_case_baseline", "test_cases", "test_cases", "start_test_cases", "interactive-prototype/prototype", { description: "Review what the application must demonstrate before handover." }),
  "interactive-prototype/prototype": review("Interactive prototype", "html_prototype", "interactive_prototype", "prototype", "start_prototype", "synthetic-data/data", { description: "Explore the application screens and check how each workflow behaves." }),
  "synthetic-data/data": review("Synthetic test data", "synthetic_dataset", "synthetic_data", "synthetic_data", "start_synthetic_data", "plan/plan", { description: "Check that the sample records cover the scenarios you need to test." }),
  "plan/plan": review("Implementation plan", "implementation_plan", "planning", "planning", "start_planning", "build/tasks", { description: "Review the work and dependencies needed to deliver your application." }),
  "build/tasks": review("Code build", "build_candidate", "build", "build", "start_build", "test/final", { description: "Track implementation tasks and the checks on the generated application." }),
  "test/final": review("Application testing", "final_test_report", "test", "final_tests", "start_final_tests", "test/handover", { description: "Review the results of the final regression on the approved build." }),
  "test/handover": review("Handover", "final_test_report", "test", null, null, null, { description: "Download the tested application and the materials for business acceptance.", handover: true }),
};

const revisionTitleAliases = {
  requirements: "requirements/review",
  "business requirement": "requirements/review",
  context: "context/package",
  "context package": "context/package",
  "er diagram": "data/model",
  "data flow": "data/flow",
  "field mapping": "data/mapping",
};

export function savedRevisionLink(systemId, label) {
  const match = /^(.+) · Version ([1-9]\d*)$/.exec(label);
  const title = match?.[1]?.trim();
  const path = title && (
    Object.keys(lifecycleViews).find((key) => lifecycleViews[key].title === title)
    ?? revisionTitleAliases[title.toLowerCase()]
  );
  return systemId && path ? `/systems/${systemId}/${path}?version=${match[2]}` : null;
}

export function runStageTitle(run, workingPath) {
  if (run.stage_run_type === "data_source_catalog") return "Data sources";
  return lifecycleViews[workingPath]?.title ?? "Clarification questions";
}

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

export const isActiveRun = (run) => (run.status === "queued" && !run.deferred) || run.status === "running";
export const isContextReviewRun = (run) => Boolean(run && (
  run.current_stage === "context_package" ||
  ["revise_context_package", "refresh_context"].includes(run.action)
));
export const needsContextAnswers = (state) => state?.current_stage === "context" &&
  state.clarification?.required > state.clarification?.answered;
export const isBuildExecution = (run) => run.is_build_execution ?? (
  ["start_build", "revise_build"].includes(run.action) ||
  (run.action === "retry_current_step" && run.current_stage === "build")
);

const dataDesignActions = new Set(["start_data_design", "decide_data_design", "revise_data_design"]);
const dataDesignProgressSteps = {
  data_mapping: "mapping",
  data_flow: "flow",
  data_model: "model",
};

// The stream can advance before the approval snapshot refreshes. Use its stage
// for navigation and progress only; never infer an artifact's approval status.
export function withDesignProgress(state, run, steps) {
  if (!run || !isActiveRun(run)) return state;
  const latest = steps.findLast((entry) => entry.stage);
  if (!latest || !Object.hasOwn(dataDesignProgressSteps, latest.stage) ||
      latest.sequence <= (run.event_sequence ?? 0) || latest.stage === run.current_stage) return state;
  const runs = state.runs.map((item) => item === run ? { ...run, current_stage: latest.stage } : item);
  return { ...state, runs };
}

export function dataDesignRunStep(run, artifacts = {}) {
  if (["start_requirements", "decide_requirements", "refresh_context", "decide_context_package", "retry_current_step"].includes(run?.action)) {
    return dataDesignProgressSteps[run.current_stage] ?? null;
  }
  if (!dataDesignActions.has(run?.action)) return null;
  const requested = run.action === "start_data_design" ? "mapping" : run.data_design_step;
  const reported = dataDesignProgressSteps[run.current_stage];
  if (reported) return reported;
  // Approval can be saved before the worker reports the next design step.
  const view = lifecycleViews[`data/${requested}`];
  if (run.action === "decide_data_design" && isActiveRun(run) && view?.step && isApproved(artifacts[view.kind])) {
    return lifecycleViews[view.next]?.step ?? view.step;
  }
  return view?.step ?? null;
}

/** A single workflow can advance into another section before it fails. */
export function latestStageRun(runs, view, artifacts = {}) {
  const stages = { context_package: "context", architecture: "solution_design", prototype: "interactive_prototype", final_tests: "test" };
  return runs.find((run) => {
    if (run.action === "chat") return false;
    if (view.step === "model" && !artifacts.entity_relationship_design &&
      dataDesignRunStep(run) === "mapping" && (
        ["flow", "model"].includes(run.data_design_step) ||
        (run.action === "retry_current_step" && isApproved(artifacts.data_flow_design))
      )) return true;
    if (view.step) return dataDesignRunStep(run, artifacts) === view.step;
    if (run.current_stage && run.current_stage !== "queued") {
      return (stages[run.current_stage] ?? run.current_stage) === view.stage;
    }
    const action = view.action ?? (view.kind === "data_source_catalog" ? "data_design" : null);
    return action && ["start", "revise", "decide"].some((prefix) => run.action === `${prefix}_${action}`);
  });
}

export function isStageFailure(run, answerArtifactId, testBlocker, conversationId) {
  if (!["failed", "cancelled"].includes(run?.status)) return false;
  if (testBlocker && conversationId && run.conversation_id === conversationId && run.status === "failed" && (
    (run.action === "decide_test_cases" && run.message === testBlocker) ||
    (run.action === "retry_current_step" && run.message === "The workflow has no failed agent step to retry.")
  )) return false;
  if (answerArtifactId && (run.requires_er_answers_for === answerArtifactId ||
      run.requires_architecture_answers_for === answerArtifactId)) return false;
  // A rejected handoff has not attempted generation of the next section.
  return run.error_code !== "section_read_only" &&
    run.message !== "This section is read-only. Only its assigned reviewer may make changes.";
}

export function retryStageCommand(run, view, answerArtifactId) {
  if (!isStageFailure(run, answerArtifactId)) return null;
  return run.conversation_id ? {action: "retry_current_step", conversation_id: run.conversation_id}
    : view.start ? {action: view.start} : null;
}

export function describeRun(run) {
  if (!run) return "";
  if (run.status === "queued" && run.current_step === "build_retry_scheduled") {
    const eligible = new Date(run.retry_eligible_at);
    return run.retry_eligible_at && eligible.getTime() > Date.now()
      ? `Automatic retry eligible from ${eligible.toLocaleString()}.`
      : "An automatic Build retry is queued.";
  }
  if (run.message === "Model request started" || run.message === "Model request measured") {
    return "AIAE is preparing the next deliverable.";
  }
  if (run.step === "coding_tools" && run.message) return run.message;
  const codingStep = /^Observed coding tool step (\d+)$/.exec(run.message ?? "");
  if (codingStep) return `Updating application files · Step ${codingStep[1]}`;
  if (run.message?.startsWith("Repairing application:")) return "Updating application files.";
  return run.message ?? "Work is queued.";
}

export const needsRecheck = (artifact) => Boolean(artifact?.review_incomplete || artifact?.review_findings?.length);

export const isApproved = (artifact) =>
  !needsRecheck(artifact) && Boolean(artifact?.approvals?.length) && artifact.approvals.every((approval) => approval.status === "approved");

export function workingRoute(state) {
  const run = state?.runs?.find((entry) => entry.action !== "chat" && isActiveRun(entry));
  if (!run) return null;
  const paths = {
    intake: "context/clarification", context: "context/clarification", clarification: "context/clarification",
    context_package: "context/package", requirements: "requirements/review",
    data_mapping: "data/mapping", data_flow: "data/flow", data_model: "data/model",
    solution_design: "design/architecture", architecture: "design/architecture",
    test_cases: "cases/cases", interactive_prototype: "interactive-prototype/prototype",
    synthetic_data: "synthetic-data/data", planning: "plan/plan", build: "build/tasks", test: "test/final",
  };
  if (run.action === "submit_answers" && (!run.current_stage || ["queued", "context"].includes(run.current_stage))) return "context/package";
  if (paths[run.current_stage]) return paths[run.current_stage];
  const step = dataDesignRunStep(run, state.artifacts);
  if (step) return `data/${step}`;
  if (run.current_stage === "data_design" || state.current_stage === "data_design") {
    if (isApproved(state.artifacts?.data_flow_design)) return "data/model";
    return isApproved(state.artifacts?.data_mapping_feasibility) ? "data/flow" : "data/mapping";
  }
  return paths[state.current_stage];
}

/** Permissions never advance the lifecycle beyond its preceding approval. */
export function openLifecycleModules(progressById, buildAwaitingApproval = false) {
  const open = {};
  for (const module of lifecycleModules) {
    if (module.id === "test" && buildAwaitingApproval) break;
    open[module.id] = progressById[module.id] ?? 0;
    if (open[module.id] < 100) break;
  }
  return open;
}

export function lifecycleNavigation({ state, openModuleIds, doneViews, route, search, intakeReady, analysisStarted, canInteract = () => true, showWorking = true }) {
  const artifacts = state?.artifacts ?? {};
  const activePath = workingRoute(state);
  const selectedRoute = route === "context/understanding" ? "context/package" : route;
  const testVersion = route.startsWith("test/") ? new URLSearchParams(search).get("version") : null;
  return lifecycleSections.map((section) => {
    const steps = section.steps.map((step) => {
      const [module, view] = step.path.split("/");
      const artifact = artifacts[lifecycleViews[step.path]?.kind];
      const current = step.path === selectedRoute;
      const completed = doneViews[module] ?? [];
      let open = openModuleIds[module] !== undefined || Boolean(artifact);
      let done = completed.includes(view);
      if (step.path === "context/inputs") { open = true; done = intakeReady || analysisStarted; }
      if (step.path === "context/clarification") open = intakeReady || analysisStarted;
      if (step.path === "context/package") open = Boolean(artifact) || completed.includes("clarification") ||
        Boolean(state?.runs?.some((run) => isActiveRun(run) && isContextReviewRun(run)));
      if (step.path === "data/mapping") open = open && (Boolean(artifact) || completed.includes("sources"));
      if (step.path === "data/flow") open = open && (Boolean(artifact) || completed.includes("mapping"));
      if (step.path === "data/model") open = open && (Boolean(artifact) || completed.includes("flow"));
      if (step.path === "test/handover") { open = isApproved(artifact); done = open; }
      const onActivePath = step.path === activePath;
      const editable = canInteract(lifecycleViews[step.path]?.kind ?? "context_package");
      if (!editable) {
        const ready = step.path === "context/inputs" ? intakeReady || analysisStarted
          : step.path === "context/clarification" ? Boolean(state?.clarification) || Boolean(artifacts.context_package)
            : step.path === "data/sources" ? Boolean(artifacts.data_source_catalog)
              : Boolean(artifact);
        open = Boolean(onActivePath || ready);
        if (step.path === "test/handover") open = isApproved(artifact);
      }
      const href = current && module === "build" ? buildPageHref(search)
        : testVersion && module === "test" ? `${step.path}?${new URLSearchParams({ version: testVersion })}`
          : step.path;
      return { ...step, open: Boolean(open || onActivePath), done, current, href, working: showWorking && onActivePath, readOnly: !editable };
    });
    const percent = Math.round(steps.filter((step) => step.done).length / steps.length * 100);
    return { ...section, percent, steps, current: steps.some((step) => step.current) };
  });
}

export function nextConversationStep(state, moduleId) {
  if (!state) return null;
  const { artifacts, clarification } = state;
  if (moduleId === "data" && state.current_stage === "data_design") {
    const path = workingRoute(state);
    if (path?.startsWith("data/")) {
      return { path, label: `View ${lifecycleViews[path].title.toLowerCase().replace(/\ber\b/g, "ER")} progress` };
    }
    if (!artifacts.data_mapping_feasibility?.approvals?.length) return { path: "data/sources", label: "Choose source files" };
  }
  const working = state.runs.some(isActiveRun);
  if (moduleId === "context" && state.current_stage === "context" &&
      state.runs.some((run) => isActiveRun(run) && isContextReviewRun(run))) {
    return { path: "context/package", label: "View Context review progress" };
  }
  if (moduleId === "context" && artifacts.context_package && !needsContextAnswers(state)) {
    return { path: "context/package", label: isApproved(artifacts.context_package) ? "View Context package" : "Review Context package" };
  }
  if (moduleId === "context" && state.current_stage === "intake" && !working && !clarification) {
    return { path: "context/inputs", label: "Open Inputs" };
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
  const title = view.title.toLowerCase().replace(/\ber\b/g, "ER");
  return {
    path,
    label: artifacts[view.kind] ? `Review ${title}` : working ? `View ${title} progress` : `Check ${title} status`,
  };
}

export function prerequisiteStep(state, stage) {
  const current = backendStages.indexOf(state.current_stage);
  if (current < 0 || current >= backendStages.indexOf(stage)) return null;
  const module = state.current_stage === "intake" ? "context"
    : Object.keys(moduleBackendStages).find((key) => moduleBackendStages[key] === state.current_stage);
  return module ? nextConversationStep(state, module) : null;
}
