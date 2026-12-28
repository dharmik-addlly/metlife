const terminalRunEvents = Object.freeze({
  agent_run_completed: "completed",
  agent_run_waiting: "waiting",
  agent_run_cancelled: "cancelled",
  build_decision_required: "waiting",
  workflow_failed: "failed",
});

// The durable log also carries message-free milestones between steps of one run.
export const lifecycleEvents = new Set([
  "agent_run_started",
  "agent_run_recovered",
  "agent_run_cancellation_requested",
  "build_resumed",
  "build_retry_scheduled",
  "stage_retry_scheduled",
  "context_package_started",
  "github_delivery_updated",
  ...["clarification", "context_package", "requirements", "data_sources", "data_mapping",
    "data_flow", "data_model", "architecture", "test_cases", "prototype", "synthetic_data",
    "planning", "build", "final_tests"].map(stage => stage + "_completed"),
  ...["context", "requirements", "data_design", "architecture", "prototype", "synthetic_data",
    "planning", "build", "final_tests"].map(stage => stage + "_approval_recorded"),
]);

export const runProgressEvents = [
  "agent_run_queued",
  "workflow_progress",
  "conversation_retry_scheduled",
  ...lifecycleEvents,
  ...Object.keys(terminalRunEvents),
];

export function runTerminalStatus(eventType) {
  return Object.hasOwn(terminalRunEvents, eventType) ? terminalRunEvents[eventType] : null;
}

function stepProgress(payload) {
  for (const unit of ["chunks", "documents"]) {
    const completed = payload[unit + "_completed"];
    const total = payload[unit + "_total"];
    if (Number.isSafeInteger(total) && Number.isSafeInteger(completed) &&
        total > 0 && completed >= 0 && completed <= total) {
      return { completed, total };
    }
  }
  return null;
}

/** Scope progress to one task even when independent work finishes out of order. */
export function updateRunProgress(steps, sequence, payload, eventType = "workflow_progress") {
  const terminal = runTerminalStatus(eventType);
  if (terminal) {
    const status = terminal === "failed" || terminal === "cancelled" ? "failed" : "done";
    return steps.map(item => item.status === "current" ? { ...item, status } : item);
  }
  if (typeof payload?.message !== "string" || !payload.message.trim()) return steps;
  const { stage, step, task_id: taskId, attempt } = payload;
  const activityKey = JSON.stringify([stage, step ?? payload.message, taskId, attempt]);
  const failed = ["failed", "cancelled"].includes(payload.status) || step === "task_needs_repair";
  const status = failed ? "failed" : payload.status === "completed" ? "done" : "current";
  const entry = { id: String(sequence), sequence, message: payload.message.trim(), stage,
    step, taskId, attempt, activityKey, status };
  const progress = stepProgress(payload);
  if (progress) entry.progress = progress;
  if (step === "draft_ready" && typeof payload.draft_preview === "string") {
    entry.draftPreview = payload.draft_preview;
  }
  const previous = [];
  for (const item of steps) {
    if (taskId && item.taskId === taskId && item.stage === stage && item.attempt > attempt) return steps;
    if (item.status !== "current") {
      previous.push(item);
    } else if (item.activityKey === activityKey) {
      entry.id = item.id;
    } else if (!item.taskId || item.taskId === taskId || (stage && item.stage !== stage)) {
      const stopped = item.taskId && (failed || item.attempt < attempt || step === "task_retry");
      previous.push({ ...item, status: stopped ? "failed" : "done" });
    } else {
      previous.push(item);
    }
  }
  return [...previous, entry];
}

/** A replayed event can lag behind the latest lifecycle snapshot. */
export function currentRunSteps(run, steps) {
  const last = steps.at(-1);
  if (!run?.message || last?.taskId || last?.status !== "current" ||
      !(last.sequence < run.event_sequence) || last.message === run.message) return steps;
  return [...steps.slice(0, -1), { ...last, status: "done" }];
}
