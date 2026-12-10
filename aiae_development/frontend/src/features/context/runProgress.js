/** Summarize a run's latest milestone per step without rewriting its stored log. */
export function updateRunProgress(steps, sequence, payload) {
  const { documents_completed: completed, documents_total: total, step } = payload;
  const documents = Number.isInteger(completed) && Number.isInteger(total) && total > 0 &&
    (step === "reading_documents" || step === "reviewing_documents");
  const reviewing = step === "reviewing_documents";
  const message = !documents ? payload.message.trim() : completed < total
    ? `${reviewing ? "Reviewing" : "Reading"} source documents · ${completed} of ${total}`
    : `${total} source ${total === 1 ? "document" : "documents"} ${reviewing ? "reviewed" : "read"}`;
  const stage = payload.stage ?? "";
  const activityKey = JSON.stringify([stage, documents ? "source_documents" : step ?? message, payload.task_id]);
  const remaining = steps.filter((item) => item.activityKey !== activityKey &&
    (item.stage !== stage || item.message !== message));
  return [...remaining, { id: String(sequence), message, stage, step, documents, activityKey }].slice(-24);
}

const work = {
  clarification: "Finding details the project documents don’t answer.",
  context_package: "Summarising the scope, rules and decisions for review.",
  requirement_baseline: "Writing the requirements and what each one must do.",
  data_mapping_feasibility: "Working out where each source field goes in the app.",
  data_flow_design: "Working out how data moves through the app.",
  entity_relationship_design: "Defining the data the app stores and how records relate.",
  architecture_design: "Designing how the application components fit together.",
  test_case_baseline: "Writing tests for the approved requirements.",
  html_prototype: "Creating screens you can click through and review.",
  synthetic_dataset: "Making sample records to exercise the test scenarios.",
  implementation_plan: "Turning the approved design into build tasks.",
  build_candidate: "Building the application from the approved plan.",
  final_test_report: "Running the tests against the built application.",
};

const deliverables = {
  clarification: "Draft questions",
  context_package: "Draft the context review",
  requirement_baseline: "Write requirements",
  data_mapping_feasibility: "Map source fields",
  data_flow_design: "Map how data moves",
  entity_relationship_design: "Define records and relationships",
  architecture_design: "Design the architecture",
  test_case_baseline: "Write test cases",
  html_prototype: "Create the interactive screens",
  synthetic_dataset: "Create sample records",
  implementation_plan: "Plan the build tasks",
  build_candidate: "Build the application",
  final_test_report: "Run application tests",
};

const retryScheduled = "stage_retry_scheduled";

export function runProgressStep(run) {
  if (run?.current_step === retryScheduled) return retryScheduled;
  return run?.status === "queued" ? "queued" : run?.current_step;
}

function currentPhase(latest, step) {
  // A recovery may already be queued while the stream still shows the previous attempt.
  return step === retryScheduled ? step : latest?.step ?? step ?? "";
}

function phaseIndex(phase) {
  if (!phase || phase === "queued" || phase === retryScheduled) return -1;
  if (phase === "completed") return 4;
  if (/saving|persist/.test(phase)) return 3;
  if (/^inputs$|inventory|repository_context|prepar|load|read|reviewing_document|reviewing_scope|organizing/.test(phase)) return 0;
  if (/check|validat|review|repair|restor|refin/.test(phase)) return 2;
  return 1;
}

export function describeCurrentWork(kind, latest, step) {
  const phase = currentPhase(latest, step);
  if (phase === retryScheduled) return "AIAE is retrying this stage automatically.";
  if (latest?.documents) return latest.message;
  const index = phaseIndex(phase);
  if (index === -1) return phase === "queued" ? "Waiting for AIAE to start." : "Starting this stage.";
  if (index === 4) return "The result is ready to review.";
  if (index === 3) return "Saving the result so you can review it.";
  if (index === 0) return "Reading the information needed for this stage.";
  if (/repair|restor|refin/.test(phase)) return "Fixing gaps found during review.";
  if (index === 2) return kind === "final_test_report" || kind === "build_candidate"
    ? "Checking that the application behaves as expected." : "Checking the result against the project inputs.";
  if (kind === "data_mapping_feasibility" && latest?.message === "Creating data sources") return "Identifying the files and fields available to the app.";
  return work[kind] ?? "Preparing the next version.";
}

export function runMilestones(kind, latest, step) {
  const active = phaseIndex(currentPhase(latest, step));
  const labels = ["Read project inputs", deliverables[kind] ?? "Prepare the result", "Check the result", "Save for review"];
  return labels.map((label, index) => ({ label, status: index < active ? "done" : index === active ? "current" : "pending" }));
}
